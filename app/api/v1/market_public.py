"""The Trip Sajao marketplace, public side. No sign-in: a guest books with a name and a phone number and keeps a secret
booking token. Only agencies the super admin approved are visible. Money goes straight to the agency; Trip Sajao earns a fee."""
import hashlib
import hmac
import logging
import secrets
import uuid
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Header, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, text

from app.api.v1 import bookings as room_api
from app.api.v1 import event_bookings as ev_api
from app.api.v1 import tour_events as ev_list
from app.core.constants import ALL_SCOPES
from app.core.db import PlatformSession
from app.core.deps import TenantContext
from app.core.redis import get_redis
from app.models import Booking, BookingStatus, MediaKind, Property, Review, Unit
from app.schemas.booking import CustomerInfo, HoldRequest
from app.schemas.tours import EventOut
from app.schemas.event_booking import EventBookingPublic, EventCustomer, EventHoldOut, EventHoldRequest, EventPaymentIn
from app.services import booking as room_svc
from app.services import event_booking as ev_svc
from app.services import media as media_svc
from app.services.events import publish
from app.services.holds import hold_key
from app.services.market import MARKET_HOLD_SECONDS, MARKET_REVIEW_SECONDS, guest_email, limit, market_ctx
from app.services.market_fee import market_fee_sync
from app.services.pricing import q

log = logging.getLogger(__name__)
from app.services.attribution import resolve_partner  # noqa: E402

router = APIRouter(prefix="/public/market", tags=["marketplace"])
TOKEN = Header(None, alias="X-Booking-Token", description="The secret returned when the booking was started")
BADGE_AT = 20        # "Reviewed by 20+ guests"


async def _ratings(session, ids: list) -> dict:
    """{property or event id: (average, count)} counting only published reviews."""
    if not ids:
        return {}
    rows = (await session.execute(text("""SELECT coalesce(property_id, event_id) AS k, round(avg(rating)::numeric, 1) AS a, count(*) AS n FROM reviews
                                           WHERE status = 'PUBLISHED' AND coalesce(property_id, event_id) = ANY(CAST(:ids AS uuid[])) GROUP BY 1"""), {"ids": [str(i) for i in ids]})).all()
    return {r[0]: (float(r[1]), r[2]) for r in rows}


def _stars(r: tuple | None) -> dict:
    avg, n = r or (None, 0)
    return {"rating": avg, "reviews": n, "reviewed_badge": n >= BADGE_AT}


_KIND = {"resort": "RESORT", "hotel": "HOTEL", "houseboat": "HOUSEBOAT"}


def _photo(meta: dict) -> str | None:
    for m in (meta or {}).get("media") or []:
        if isinstance(m, dict) and m.get("url") and m.get("type", "image") in ("image", "photo"):
            return m["url"]
    return None


def _photos(meta: dict, n: int = 12) -> list[str]:
    return [m["url"] for m in ((meta or {}).get("media") or []) if isinstance(m, dict) and m.get("url") and m.get("type", "image") in ("image", "photo")][:n]


_AGENCY = "t.market_status = 'APPROVED' AND t.status = 'ACTIVE'"


# ----------------------------------------------------------------------------- browse
@router.get("/listings", summary="Everything that can be booked on Trip Sajao",
            description="`kind` narrows to resorts, hotels, houseboats or events. `q` searches names and places.")
async def listings(kind: Optional[Literal["resort", "hotel", "houseboat", "events"]] = None, q_: Optional[str] = Query(None, alias="q", max_length=80),
                   limit_: int = Query(24, alias="limit", ge=1, le=60), offset: int = Query(0, ge=0)):
    like = f"%{q_.strip().lower()}%" if q_ and q_.strip() else None
    items: list[dict] = []
    async with PlatformSession() as s:
        if kind != "events":
            rows = (await s.execute(text(f"""
                SELECT p.id, p.name, p.type, p.location, p.city, p.country, p.verified, p.metadata, t.name AS agency, t.market_slug AS slug,
                       min(r.weekday_price) AS from_price, coalesce(t.settings_json->'company'->>'currency', 'BDT') AS currency,
                       count(u.id) FILTER (WHERE u.is_active) AS units
                FROM properties p JOIN tenants t ON t.id = p.tenant_id
                LEFT JOIN units u ON u.property_id = p.id AND u.tenant_id = p.tenant_id
                LEFT JOIN pricing_rules r ON r.unit_id = u.id AND r.tenant_id = u.tenant_id
                WHERE {_AGENCY} AND p.is_active AND NOT p.market_hidden AND NOT p.is_rate_card AND (CAST(:ty AS text) IS NULL OR p.type = :ty)
                  AND (CAST(:like AS text) IS NULL OR lower(p.name || ' ' || coalesce(p.location, '') || ' ' || coalesce(p.city, '') || ' ' || t.name) LIKE :like)
                GROUP BY p.id, t.id HAVING count(u.id) FILTER (WHERE u.is_active) > 0 ORDER BY p.created_at DESC"""),
                {"ty": _KIND.get(kind) if kind else None, "like": like})).mappings().all()
            for r in rows:
                items.append({"type": "property", "kind": r["type"].lower(), "id": str(r["id"]), "agency_slug": r["slug"], "agency": r["agency"], "name": r["name"],
                              "location": r["location"] or r["city"], "city": r["city"], "country": r["country"], "verified": r["verified"], "image": _photo(r["metadata"]), "units": r["units"], "currency": r["currency"],
                              "from_price": None if r["from_price"] is None else str(Decimal(r["from_price"]).quantize(Decimal("1")))})
        if kind in (None, "events"):
            rows = (await s.execute(text(f"""
                SELECT e.id, e.slug AS event_slug, e.title, e.location, e.starts_on, e.ends_on, e.price, e.currency, e.seats, e.cover_image,
                       t.name AS agency, t.market_slug AS slug,
                       CASE WHEN e.seats IS NULL THEN NULL ELSE greatest(e.seats - coalesce((SELECT sum(b.seats) FROM event_bookings b WHERE b.event_id = e.id
                            AND (b.status IN ('CONFIRMED','PAYMENT_SUBMITTED') OR (b.status = 'HOLD' AND b.hold_expires_at > now()))), 0), 0) END AS seats_left
                FROM tour_events e JOIN tenants t ON t.id = e.tenant_id
                WHERE {_AGENCY} AND e.status = 'PUBLISHED' AND e.ends_on >= current_date
                  AND (CAST(:like AS text) IS NULL OR lower(e.title || ' ' || coalesce(e.location, '') || ' ' || t.name) LIKE :like)
                ORDER BY e.starts_on"""), {"like": like})).mappings().all()
            for r in rows:
                items.append({"type": "event", "kind": "events", "id": str(r["id"]), "slug": r["event_slug"], "agency_slug": r["slug"], "agency": r["agency"],
                              "name": r["title"], "location": r["location"], "image": r["cover_image"], "starts_on": r["starts_on"], "ends_on": r["ends_on"],
                              "from_price": str(Decimal(r["price"]).quantize(Decimal("1"))), "currency": r["currency"], "seats_left": r["seats_left"]})
        rt = await _ratings(s, [UUID(i["id"]) for i in items])
    for i in items:
        i.update(_stars(rt.get(UUID(i["id"]))))
    total = len(items)
    return {"total": total, "items": items[offset:offset + limit_]}


@router.get("/agencies/{slug}", summary="One agency with everything it lists")
async def agency(slug: str):
    async with PlatformSession() as s:
        t = (await s.execute(text(f"SELECT t.id, t.name, t.market_blurb FROM tenants t WHERE t.market_slug = :s AND {_AGENCY}"), {"s": slug})).mappings().first()
    if t is None:
        raise HTTPException(404, "Agency not found")
    data = await listings(None, None, 60, 0)
    mine = [i for i in data["items"] if i["agency_slug"] == slug]
    return {"slug": slug, "name": t["name"], "about": t["market_blurb"], "items": mine}


async def _visible(ctx: TenantContext, property_id: UUID) -> Property:
    """A property the super admin has hidden is not on the marketplace: it cannot be seen, priced or booked."""
    p = (await ctx.session.execute(select(Property).where(Property.id == property_id, Property.tenant_id == ctx.tenant.id, Property.is_active.is_(True),
                                                          Property.market_hidden.is_(False), Property.is_rate_card.is_(False)))).scalar_one_or_none()
    if p is None:
        raise HTTPException(404, "Property not found")
    return p


@router.get("/{slug}/properties/{property_id}", summary="One property with its rooms or cabins")
async def property_detail(property_id: UUID, ctx: TenantContext = Depends(market_ctx)):
    p = await _visible(ctx, property_id)
    rows = (await ctx.session.execute(text("""
        SELECT u.id, u.unit_name, u.type, u.capacity, u.facilities_json, r.weekday_price, r.weekend_price
        FROM units u LEFT JOIN pricing_rules r ON r.unit_id = u.id AND r.tenant_id = u.tenant_id
        WHERE u.property_id = :p AND u.is_active ORDER BY u.unit_name"""), {"p": p.id})).mappings().all()
    meta = p.metadata_json or {}
    stars = _stars((await _ratings(ctx.session, [p.id])).get(p.id))
    return {**stars, "id": p.id, "type": p.type.value.lower(), "name": p.name, "location": p.location or p.city, "city": p.city, "country": p.country, "getting_there": p.getting_there, "verified": p.verified,
            "description": meta.get("description"),
            "amenities": meta.get("amenities") or [], "photos": _photos(meta), "agency": ctx.tenant.name, "agency_slug": ctx.tenant.market_slug,
            "currency": (ctx.tenant.settings_json.get("company") or {}).get("currency", "BDT"),
            "units": [{"id": r["id"], "name": r["unit_name"], "type": r["type"].lower() if isinstance(r["type"], str) else r["type"].value.lower(), "capacity": r["capacity"],
                       "facilities": r["facilities_json"] or [], "weekday_price": None if r["weekday_price"] is None else str(r["weekday_price"]),
                       "weekend_price": None if r["weekend_price"] is None else str(r["weekend_price"])} for r in rows]}


@router.get("/{slug}/properties/{property_id}/availability", summary="Rooms free for these dates, with the total price")
async def availability(property_id: UUID, check_in: date, check_out: date, guests: int = Query(1, ge=1, le=100), ctx: TenantContext = Depends(market_ctx)):
    await _visible(ctx, property_id)
    return await room_api.availability(property_id, check_in, check_out, guests, ctx)


@router.get("/{slug}/events/{event_slug}", summary="One event")
async def event_detail(event_slug: str, ctx: TenantContext = Depends(market_ctx)):
    ev = await ev_list.one(event_slug, ctx)
    d = EventOut.model_validate(ev).model_dump(mode="json")
    d.update(agency=ctx.tenant.name, agency_slug=ctx.tenant.market_slug, **_stars((await _ratings(ctx.session, [ev.id])).get(ev.id)))
    return d


# ----------------------------------------------------------------------------- rooms: book with a name and a phone
class RoomBook(BaseModel):
    unit_id: UUID
    check_in: date
    check_out: date
    guests: int = Field(default=1, ge=1, le=100)
    name: str = Field(min_length=2, max_length=200)
    phone: str = Field(min_length=6, max_length=40)
    email: Optional[EmailStr] = None
    notes: Optional[str] = Field(default=None, max_length=1000)


class RoomPay(BaseModel):
    method: str = Field(min_length=2, max_length=60, description="For example bKash, Nagad, Bank transfer")
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    trx_id: Optional[str] = Field(default=None, max_length=80)
    sender: Optional[str] = Field(default=None, max_length=80)
    note: Optional[str] = Field(default=None, max_length=300)


def _pending(b: Booking) -> bool:
    return bool(b.guest_payment_json and b.guest_payment_json.get("status") == "SUBMITTED")


def _th(token: str) -> str:
    return hashlib.sha256((token or "").encode()).hexdigest()


async def _mine(ctx: TenantContext, ref: str, token: str | None, *, lock: bool = False) -> Booking:
    stmt = select(Booking).where(Booking.tenant_id == ctx.tenant.id, Booking.booking_ref == ref, Booking.source == "MARKETPLACE")
    if lock:
        stmt = stmt.with_for_update()
    b = (await ctx.session.execute(stmt)).scalar_one_or_none()
    if b is None or not b.guest_token_hash or not hmac.compare_digest(b.guest_token_hash, _th(token or "")):
        raise HTTPException(404, "Booking not found")
    return b


async def _room_view(ctx: TenantContext, b: Booking) -> dict:
    now = datetime.now(timezone.utc)
    status = b.status.value if hasattr(b.status, "value") else str(b.status)
    if status == "HOLD" and b.hold_expires_at and b.hold_expires_at <= now and not _pending(b):
        status = "EXPIRED"
    u = (await ctx.session.execute(select(Unit.unit_name, Property.name, Property.location).join(Property, Property.id == Unit.property_id)
                                   .where(Unit.id == b.unit_id))).first()
    claim = b.guest_payment_json or None
    review = await _review_state(ctx, "PROPERTY", b, ok=status == "CONFIRMED" and b.check_out <= date.today())
    return {"review": review, "booking_ref": b.booking_ref, "status": status, "agency": ctx.tenant.name, "property": u[1] if u else None, "unit": u[0] if u else None,
            "location": u[2] if u else None, "check_in": b.check_in, "check_out": b.check_out, "guests": b.guests, "currency": b.currency,
            "total_amount": str(b.total_amount), "paid_amount": str(b.paid_amount), "balance_due": str(q(b.total_amount - b.paid_amount)),
            "minimum_to_confirm": str(room_svc.deposit_for(ctx, b.total_amount)), "pay_to": ctx.tenant.market_pay_info,
            "seconds_left": max(int((b.hold_expires_at - now).total_seconds()), 0) if status == "HOLD" and b.hold_expires_at and not _pending(b) else None,
            "payment": None if not claim else {k: v for k, v in claim.items() if k != "proofs"} | {"proofs": len(claim.get("proofs", []))},
            "proofs": len(b.proofs_json or []), "customer": {"name": (b.customer_info_json or {}).get("name"), "phone": (b.customer_info_json or {}).get("phone")}}


@router.post("/{slug}/rooms/book", status_code=201, summary="Step 1: hold a room for 30 minutes (name and phone only)")
async def room_book(body: RoomBook, request: Request, ctx: TenantContext = Depends(market_ctx)):
    await limit(request, "book", 30, 3600)
    shown = (await ctx.session.execute(text("""SELECT 1 FROM units u JOIN properties p ON p.id = u.property_id AND p.tenant_id = u.tenant_id
                                               WHERE u.id = :u AND u.tenant_id = :t AND p.is_active AND NOT p.market_hidden AND NOT p.is_rate_card"""), {"u": body.unit_id, "t": ctx.tenant.id})).first()
    if shown is None:
        raise HTTPException(404, "Room not found")
    cust = CustomerInfo(name=body.name.strip(), email=guest_email(body.email, body.phone), phone=body.phone.strip(), notes=body.notes)
    req = HoldRequest(unit_id=body.unit_id, check_in=body.check_in, check_out=body.check_out, guests=body.guests, customer=cust)
    partner = await resolve_partner(ctx.session, ctx.tenant.id, request, rooms_only=True)
    b = await room_svc.create_hold(ctx, req, partner, None, ttl=MARKET_HOLD_SECONDS)
    token = secrets.token_urlsafe(24)
    b.source, b.guest_token_hash = "MARKETPLACE", _th(token)
    b.platform_fee_percent = Decimal(ctx.tenant.market_fee_percent)
    await ctx.session.flush()
    out = {"token": token, **await _room_view(ctx, b), "booking_id": b.id}
    tid, bid, uid = ctx.tenant.id, b.id, b.unit_id
    await ctx.session.commit()
    try:
        await get_redis().set(hold_key(tid, bid), "1", ex=MARKET_HOLD_SECONDS)
    except Exception:  # noqa: BLE001 - the sweep still releases the hold
        log.warning("redis hold key not set for %s", bid, exc_info=True)
    await publish(tid, "unit.hold", {"unit_id": uid, "booking_id": bid, "status": "ON_HOLD"})
    out.pop("booking_id")
    return out


@router.get("/{slug}/rooms/{ref}", summary="Show one booking to the guest (needs the booking token)")
async def room_status(ref: str, token: str | None = TOKEN, ctx: TenantContext = Depends(market_ctx)):
    return await _room_view(ctx, await _mine(ctx, ref, token))


@router.post("/{slug}/rooms/{ref}/proof", status_code=201, summary="Step 2: upload a payment screenshot (multipart field `file`)")
async def room_proof(ref: str, file: UploadFile = File(...), token: str | None = TOKEN, ctx: TenantContext = Depends(market_ctx)):
    b = await _mine(ctx, ref, token, lock=True)
    if b.status == BookingStatus.CANCELLED:
        raise HTTPException(410, "This booking was released. Please book again")
    if b.status == BookingStatus.HOLD and b.hold_expires_at and b.hold_expires_at <= datetime.now(timezone.utc) and not _pending(b):
        raise HTTPException(410, "The time is over and the room was released. Please book again")
    if len(b.proofs_json or []) >= 5:
        raise HTTPException(429, "Too many screenshots for this booking")
    asset = await media_svc.store_upload(ctx.session, ctx.tenant, None, file, f"Payment proof {b.booking_ref}", None, ["payment-proof"])
    if asset.kind != MediaKind.IMAGE:
        media_svc.remove_files(asset)
        await ctx.session.delete(asset)
        raise HTTPException(422, "Please upload a photo or screenshot")
    url = media_svc.describe(asset)["url"]
    b.proofs_json = [*(b.proofs_json or []), url]
    return {"url": url, "proofs": len(b.proofs_json)}


@router.post("/{slug}/rooms/{ref}/payment", summary="Step 3: tell us how you paid; the agency checks the money and confirms")
async def room_payment(ref: str, body: RoomPay, token: str | None = TOKEN, ctx: TenantContext = Depends(market_ctx)):
    b = await _mine(ctx, ref, token, lock=True)
    now = datetime.now(timezone.utc)
    if b.status == BookingStatus.CANCELLED or (b.status == BookingStatus.HOLD and b.hold_expires_at and b.hold_expires_at <= now and not _pending(b)):
        raise HTTPException(410, "The time is over and the room was released. Please book again")
    if b.guest_payment_json and b.guest_payment_json.get("status") == "SUBMITTED":
        raise HTTPException(409, "A payment is already waiting to be checked")
    if not b.proofs_json:
        raise HTTPException(422, "Upload a screenshot of the payment first")
    remaining = q(b.total_amount - b.paid_amount)
    if remaining <= 0:
        raise HTTPException(409, "This booking is already fully paid")
    amount = q(body.amount)
    if amount > remaining:
        raise HTTPException(422, f"The amount is more than what is due ({remaining})")
    if b.status == BookingStatus.HOLD:
        need = room_svc.deposit_for(ctx, b.total_amount)
        if amount < need:
            raise HTTPException(422, f"Pay at least {need} to hold the room")
    b.guest_payment_json = {"method": body.method.strip(), "amount": str(amount), "trx_id": body.trx_id, "sender": body.sender, "note": body.note,
                            "proofs": list(b.proofs_json), "status": "SUBMITTED", "submitted_at": now.isoformat()}
    b.proofs_json = []
    if b.status == BookingStatus.HOLD:        # the room stays reserved while the agency looks at the payment
        await ctx.session.execute(text("UPDATE bookings SET hold_expires_at = clock_timestamp() + make_interval(secs => :s) WHERE id = :i"), {"s": MARKET_REVIEW_SECONDS, "i": b.id})
    await ctx.session.flush()
    await ctx.session.refresh(b)
    tid, bid = ctx.tenant.id, b.id
    view = await _room_view(ctx, b)
    await ctx.session.commit()
    try:
        await get_redis().set(hold_key(tid, bid), "1", ex=MARKET_REVIEW_SECONDS)
    except Exception:  # noqa: BLE001
        log.warning("redis hold key not extended for %s", bid, exc_info=True)
    return view


# ----------------------------------------------------------------------------- events: reuse the event booking flow
class EventBook(BaseModel):
    seats: int = Field(default=1, ge=1, le=50)
    name: str = Field(min_length=2, max_length=200)
    phone: str = Field(min_length=6, max_length=40)
    email: Optional[EmailStr] = None
    guest_names: list[str] = Field(default_factory=list, max_length=50)
    notes: Optional[str] = Field(default=None, max_length=1000)


async def _ev(ctx: TenantContext, ref: str, token: str | None, lock: bool = False):
    b = await ev_svc.get_for_guest(ctx, ref, token or "", lock=lock)
    if b.source != "MARKETPLACE":
        raise HTTPException(404, "Booking not found")
    return b


def _ev_pub(ctx: TenantContext, b, ev) -> dict:
    d = ev_api._public(b, ev).model_dump(mode="json")
    d.update(agency=ctx.tenant.name, pay_to=ctx.tenant.market_pay_info, event_slug=ev.slug, starts_on=ev.starts_on, ends_on=ev.ends_on)
    return d


@router.post("/{slug}/events/{event_slug}/book", status_code=201, summary="Step 1: hold seats for 30 minutes (name and phone only)")
async def event_book(event_slug: str, body: EventBook, request: Request, ctx: TenantContext = Depends(market_ctx)):
    await limit(request, "book", 30, 3600)
    ev = await ev_list.one(event_slug, ctx)
    cust = EventCustomer(name=body.name.strip(), email=guest_email(body.email, body.phone), phone=body.phone.strip(), guest_names=body.guest_names, notes=body.notes)
    partner = await resolve_partner(ctx.session, ctx.tenant.id, request)
    b, token, ev = await ev_svc.create_hold(ctx, ev.id, body.seats, cust.model_dump(mode="json"), partner, ttl=MARKET_HOLD_SECONDS)
    b.source, b.platform_fee_percent = "MARKETPLACE", Decimal(ctx.tenant.market_fee_percent)
    await ctx.session.flush()
    await ctx.session.refresh(b)
    return {"token": token, "seconds_left": MARKET_HOLD_SECONDS, **_ev_pub(ctx, b, ev)}


@router.get("/{slug}/event-bookings/{ref}", summary="Show one event booking to the guest (needs the booking token)")
async def event_status(ref: str, token: str | None = TOKEN, ctx: TenantContext = Depends(market_ctx)):
    b = await _ev(ctx, ref, token)
    if b.status == "HOLD" and b.hold_expires_at and b.hold_expires_at <= datetime.now(timezone.utc):
        b.status, b.hold_expires_at = "EXPIRED", None
    ev = await ev_api._event_of(ctx, b)
    out = _ev_pub(ctx, b, ev)
    out["review"] = await _review_state(ctx, "EVENT", b, ok=b.status == "CONFIRMED" and ev.ends_on <= date.today())
    out["seconds_left"] = max(int((b.hold_expires_at - datetime.now(timezone.utc)).total_seconds()), 0) if b.status == "HOLD" and b.hold_expires_at else None
    return out


@router.post("/{slug}/event-bookings/{ref}/proof", status_code=201, summary="Step 2: upload a payment screenshot (multipart field `file`)")
async def event_proof(ref: str, file: UploadFile = File(...), token: str | None = TOKEN, ctx: TenantContext = Depends(market_ctx)):
    await _ev(ctx, ref, token)
    return await ev_api.upload_proof(ref, file, token, ctx)


@router.post("/{slug}/event-bookings/{ref}/payment", summary="Step 3: tell us how you paid; the agency checks the money and confirms")
async def event_payment(ref: str, body: EventPaymentIn, token: str | None = TOKEN, ctx: TenantContext = Depends(market_ctx)):
    await _ev(ctx, ref, token)
    res = await ev_api.submit_payment(ref, body, token, ctx)
    b = await _ev(ctx, ref, token)
    return _ev_pub(ctx, b, await ev_api._event_of(ctx, b))


# ----------------------------------------------------------------------------- reviews: only guests with a confirmed, finished booking
class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5, description="1 (poor) to 5 (excellent)")
    comment: Optional[str] = Field(default=None, max_length=2000)


async def _review_state(ctx: TenantContext, kind: str, b, *, ok: bool) -> dict:
    col = Review.booking_id if kind == "PROPERTY" else Review.event_booking_id
    r = (await ctx.session.execute(select(Review).where(Review.tenant_id == ctx.tenant.id, col == b.id))).scalar_one_or_none()
    return {"can_review": bool(ok and r is None), "done": r is not None, "rating": r.rating if r else None, "comment": r.comment if r else None,
            "reply": r.reply if r else None, "hidden": bool(r and r.status == "HIDDEN")}


def _first(name: str | None) -> str:
    parts = (name or "").split()
    return "Guest" if not parts else parts[0] if len(parts) == 1 else f"{parts[0]} {parts[-1][0]}."


async def _reviews_of(ctx: TenantContext, col, target_id: UUID, limit_: int, offset: int) -> dict:
    where = (Review.tenant_id == ctx.tenant.id, col == target_id, Review.status == "PUBLISHED")
    avg, n = (await ctx.session.execute(select(func.avg(Review.rating), func.count()).where(*where))).one()
    spread = dict((await ctx.session.execute(select(Review.rating, func.count()).where(*where).group_by(Review.rating))).all())
    rows = (await ctx.session.execute(select(Review).where(*where).order_by(Review.created_at.desc()).limit(limit_).offset(offset))).scalars().all()
    return {"rating": None if avg is None else round(float(avg), 1), "reviews": n, "reviewed_badge": n >= BADGE_AT, "spread": {str(i): spread.get(i, 0) for i in range(5, 0, -1)},
            "items": [{"rating": r.rating, "comment": r.comment, "guest": _first(r.guest_name), "date": r.created_at.date(), "reply": r.reply, "replied_on": r.replied_at and r.replied_at.date(),
                       "agency": ctx.tenant.name} for r in rows]}


@router.get("/{slug}/properties/{property_id}/reviews", summary="What guests wrote about a property (published reviews only)")
async def property_reviews(property_id: UUID, limit_: int = Query(10, alias="limit", ge=1, le=50), offset: int = Query(0, ge=0), ctx: TenantContext = Depends(market_ctx)):
    await _visible(ctx, property_id)
    return await _reviews_of(ctx, Review.property_id, property_id, limit_, offset)


@router.get("/{slug}/events/{event_slug}/reviews", summary="What guests wrote about an event (published reviews only)")
async def event_reviews(event_slug: str, limit_: int = Query(10, alias="limit", ge=1, le=50), offset: int = Query(0, ge=0), ctx: TenantContext = Depends(market_ctx)):
    ev = await ev_list.one(event_slug, ctx)
    return await _reviews_of(ctx, Review.event_id, ev.id, limit_, offset)


@router.post("/{slug}/rooms/{ref}/review", status_code=201, summary="Review your stay (needs the booking token; only after the stay, once)")
async def review_room(ref: str, body: ReviewIn, request: Request, token: str | None = TOKEN, ctx: TenantContext = Depends(market_ctx)):
    await limit(request, "review", 10, 3600)
    b = await _mine(ctx, ref, token, lock=True)
    status = b.status.value if hasattr(b.status, "value") else str(b.status)
    if status != "CONFIRMED":
        raise HTTPException(409, "Only a confirmed booking can be reviewed")
    if b.check_out > date.today():
        raise HTTPException(409, "You can review after your stay ends")
    st = await _review_state(ctx, "PROPERTY", b, ok=True)
    if st["done"]:
        raise HTTPException(409, "You have already reviewed this booking")
    ctx.session.add(Review(tenant_id=ctx.tenant.id, kind="PROPERTY", property_id=b.property_id, booking_id=b.id, rating=body.rating, comment=(body.comment or "").strip() or None,
                           guest_name=(b.customer_info_json or {}).get("name")))
    await ctx.session.flush()
    return {"ok": True}


@router.post("/{slug}/event-bookings/{ref}/review", status_code=201, summary="Review the trip (needs the booking token; only after it ends, once)")
async def review_event(ref: str, body: ReviewIn, request: Request, token: str | None = TOKEN, ctx: TenantContext = Depends(market_ctx)):
    await limit(request, "review", 10, 3600)
    b = await _ev(ctx, ref, token, lock=True)
    ev = await ev_api._event_of(ctx, b)
    if b.status != "CONFIRMED":
        raise HTTPException(409, "Only a confirmed booking can be reviewed")
    if ev.ends_on > date.today():
        raise HTTPException(409, "You can review after the trip ends")
    st = await _review_state(ctx, "EVENT", b, ok=True)
    if st["done"]:
        raise HTTPException(409, "You have already reviewed this booking")
    ctx.session.add(Review(tenant_id=ctx.tenant.id, kind="EVENT", event_id=ev.id, event_booking_id=b.id, rating=body.rating, comment=(body.comment or "").strip() or None,
                           guest_name=(b.customer_info_json or {}).get("name")))
    await ctx.session.flush()
    return {"ok": True}
