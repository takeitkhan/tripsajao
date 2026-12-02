import logging
from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select

from app.core.config import settings
from app.core.deps import TenantContext, authorize, get_or_404, paginate
from app.core.redis import get_redis
from app.models import Booking, BookingStatus, Partner, Property, Unit, UnitType
from app.schemas.booking import (AvailableUnit, BookingOut, CancelRequest, ConfirmOut, ConfirmRequest, HoldOut,
                                 HoldRequest)
from app.schemas.common import Page, Pagination
from app.models.channel import ChannelAgreement
from app.services import booking as svc
from app.services import channel as ch
from app.services.attribution import resolve_partner
from app.services.events import publish
from app.services.holds import hold_key
from app.services.pricing import q
from app.services.visual import live_status
from app.services.pricing import quote_for_unit

log = logging.getLogger(__name__)
router = APIRouter(prefix="/bookings", tags=["bookings"])


@router.get("/availability", response_model=list[AvailableUnit], summary="Units available for a date range, with total price")
async def availability(property_id: UUID, check_in: date, check_out: date, guests: int = Query(1, ge=1),
                       ctx: TenantContext = Depends(authorize("availability:read"))):
    if check_out <= check_in:
        raise HTTPException(422, "check_out must be after check_in")
    await get_or_404(ctx, Property, property_id, "Property")
    units, live = await live_status(ctx.session, ctx.tenant.id, property_id, check_in, check_out)
    out = []
    for u in units:
        if live[u.id]["status"] != "AVAILABLE" or u.capacity < guests:
            continue
        try:
            stay = await quote_for_unit(ctx.session, ctx.tenant.id, u.id, check_in, check_out)
        except HTTPException:
            continue                       # unit without pricing is not sellable
        out.append(AvailableUnit(unit_id=u.id, unit_name=u.unit_name, unit_type=u.type.value, capacity=u.capacity,
                                 facilities=u.facilities_json, currency=stay.currency, total=stay.total))
    return out


async def _staff_sale(ctx: TenantContext, body: HoldRequest) -> svc.ChannelSale:
    """The owner's own staff books a room on behalf of an agency partner that holds an active agreement covering this property."""
    unit = (await ctx.session.execute(select(Unit).where(Unit.id == body.unit_id, Unit.tenant_id == ctx.tenant.id))).scalar_one_or_none()
    if unit is None:
        raise HTTPException(404, "Unit not found")
    ag = await ctx.session.get(ChannelAgreement, body.agreement_id)
    if ag is None or ag.supplier_tenant_id != ctx.tenant.id or ag.status != "ACTIVE":
        raise HTTPException(404, "Agency Partner agreement not found or not active")
    grant = {g.property_id: g for g in await ch.grants_of(ctx.session, ag.id)}.get(unit.property_id)
    if grant is None:
        raise HTTPException(422, f"{ag.reseller_name} is not allowed to sell this property")
    return ch.sale_for(ag, grant)


@router.get("/sources", summary="Who can be credited with a booking of this property: partners and agency partners, with their commission")
async def sources(property_id: UUID, ctx: TenantContext = Depends(authorize("bookings:manage"))):
    partners = (await ctx.session.execute(select(Partner).where(Partner.tenant_id == ctx.tenant.id, Partner.is_active.is_(True))
                                          .order_by(Partner.name))).scalars().all()
    resellers = []
    ags = (await ctx.session.execute(select(ChannelAgreement).where(ChannelAgreement.supplier_tenant_id == ctx.tenant.id,
                                                                    ChannelAgreement.status == "ACTIVE").order_by(ChannelAgreement.reseller_name))).scalars().all()
    for ag in ags:
        grant = {g.property_id: g for g in await ch.grants_of(ctx.session, ag.id)}.get(property_id)
        if grant is not None:
            kind, value = ch.terms_for(ag, grant)
            resellers.append({"agreement_id": ag.id, "name": ag.reseller_name, "commission_type": kind, "commission_value": value})
    return {"partners": [{"id": p.id, "name": p.name, "commission_type": p.commission_type.value, "commission_value": p.commission_value} for p in partners],
            "resellers": resellers}


@router.post("/hold", response_model=HoldOut, status_code=status.HTTP_201_CREATED,
             summary="Start checkout: lock the unit for 10 minutes (partner auto-attributed from cookie)")
async def hold(body: HoldRequest, request: Request, ctx: TenantContext = Depends(authorize("bookings:hold", "bookings:create"))):
    if body.discount_value is not None and (ctx.principal.kind != "user" or not ({"*", "bookings:manage"} & ctx.principal.scopes)):
        raise HTTPException(403, "Only staff who can manage bookings may give a discount")
    is_staff = ctx.principal.kind == "user" and bool({"*", "bookings:manage"} & ctx.principal.scopes)
    if (body.partner_id or body.agreement_id) and not is_staff:
        raise HTTPException(403, "Only staff who can manage bookings may choose who sold a stay")
    partner, sale = None, None
    if body.partner_id:
        partner = (await ctx.session.execute(select(Partner).where(Partner.id == body.partner_id, Partner.tenant_id == ctx.tenant.id,
                                                                   Partner.is_active.is_(True)))).scalar_one_or_none()
        if partner is None:
            raise HTTPException(404, "Partner not found")
    elif body.agreement_id:
        sale = await _staff_sale(ctx, body)
    else:
        partner = await resolve_partner(ctx.session, ctx.tenant.id, request, rooms_only=True)
    booking = await svc.create_hold(ctx, body, partner, sale)
    ttl = svc.hold_seconds(ctx)
    deposit = svc.deposit_for(ctx, booking.total_amount)
    out = HoldOut(booking_id=booking.id, booking_ref=booking.booking_ref, status=booking.status, unit_id=booking.unit_id,
                  check_in=booking.check_in, check_out=booking.check_out,
                  nights=(booking.check_out - booking.check_in).days, currency=booking.currency,
                  total_amount=booking.total_amount, discount_amount=booking.discount_amount, deposit_amount=deposit, hold_expires_at=booking.hold_expires_at,
                  seconds_remaining=ttl, price_breakdown=booking.price_breakdown_json,
                  partner_attributed=booking.partner_id is not None)
    tenant_id = ctx.tenant.id
    await ctx.session.commit()          # DB row is durable BEFORE the Redis timer starts
    try:
        await get_redis().set(hold_key(tenant_id, booking.id), "1", ex=ttl)   # expiry -> keyspace event -> release
    except Exception:  # noqa: BLE001 - the Celery sweep still releases the hold
        log.warning("redis hold key not set for %s", booking.id, exc_info=True)
    await publish(tenant_id, "unit.hold", {"unit_id": booking.unit_id, "booking_id": booking.id, "status": "ON_HOLD"})
    return out


@router.post("/confirm", response_model=ConfirmOut, summary="Confirm a hold with full or partial (deposit) payment")
async def confirm(body: ConfirmRequest, ctx: TenantContext = Depends(authorize("bookings:create"))):
    booking = await svc.confirm_payment(ctx, body)
    out = ConfirmOut(booking_id=booking.id, booking_ref=booking.booking_ref, status=booking.status,
                     total_amount=booking.total_amount, paid_amount=booking.paid_amount,
                     balance_due=q(booking.total_amount - booking.paid_amount),
                     payment_state="PAID" if booking.paid_amount >= booking.total_amount else "PARTIAL")
    tenant_id = ctx.tenant.id
    await ctx.session.commit()
    try:
        await get_redis().delete(hold_key(tenant_id, booking.id))      # stop the release timer
    except Exception:  # noqa: BLE001
        log.warning("redis hold key not deleted", exc_info=True)
    await publish(tenant_id, "unit.booked", {"unit_id": booking.unit_id, "booking_id": booking.id, "status": "BOOKED"})
    try:
        from app.workers.celery_app import celery_app
        celery_app.send_task("app.workers.tasks.send_booking_confirmation", args=[str(tenant_id), str(booking.id)], countdown=2)
    except Exception:  # noqa: BLE001
        log.warning("could not enqueue confirmation email", exc_info=True)
    return out


@router.get("", response_model=Page[BookingOut], summary="List bookings")
async def list_bookings(status_: BookingStatus | None = Query(None, alias="status"), unit_id: UUID | None = None,
                        partner_id: UUID | None = None, pg: Pagination = Depends(),
                        ctx: TenantContext = Depends(authorize("bookings:read"))):
    stmt = select(Booking).where(Booking.tenant_id == ctx.tenant.id).order_by(Booking.created_at.desc())
    if status_:
        stmt = stmt.where(Booking.status == status_)
    if unit_id:
        stmt = stmt.where(Booking.unit_id == unit_id)
    if partner_id:
        stmt = stmt.where(Booking.partner_id == partner_id)
    return await paginate(ctx.session, stmt, pg)


@router.get("/{booking_id}", response_model=BookingOut, summary="Get booking")
async def get_booking(booking_id: UUID, ctx: TenantContext = Depends(authorize("bookings:read"))):
    return await get_or_404(ctx, Booking, booking_id, "Booking")


@router.post("/{booking_id}/cancel", response_model=BookingOut, summary="Cancel booking (reverses partner commission)")
async def cancel(booking_id: UUID, body: CancelRequest, ctx: TenantContext = Depends(authorize("bookings:manage"))):
    booking = await svc.cancel_booking(ctx, booking_id, body.reason)
    await publish(ctx.tenant.id, "unit.released", {"unit_id": booking.unit_id, "booking_id": booking.id, "status": "AVAILABLE"})
    return booking
