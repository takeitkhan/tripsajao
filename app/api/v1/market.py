"""The agency's own side of the Trip Sajao marketplace: opt in, see what it owes, and check guests' payments."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from app.core.db import PlatformSession
from app.core.deps import TenantContext, authorize, get_or_404
from app.core.redis import get_redis
from app.models import Booking, MarketClaim
from app.services.holds import hold_key
from app.services.market import MARKET_HOLD_SECONDS, claim_dict, dues_dict, dues_for, market_bookings, unique_slug

router = APIRouter(prefix="/market", tags=["marketplace"])


class JoinIn(BaseModel):
    blurb: str | None = Field(default=None, max_length=400, description="A short line about the agency, shown on Trip Sajao")
    pay_info: str = Field(min_length=5, max_length=600, description="Where guests send money, for example: bKash 01XXXXXXXXX (personal)")


class RejectIn(BaseModel):
    reason: str = Field(min_length=2, max_length=300)


async def _state(ctx: TenantContext) -> dict:
    t = ctx.tenant
    async with PlatformSession() as s:
        row = (await s.execute(text("SELECT market_status, market_slug, market_fee_percent, market_blurb, market_pay_info FROM tenants WHERE id = :i"), {"i": t.id})).one()
        d = (await dues_for(s, [t.id])).get(t.id)
        claims = (await s.execute(select(MarketClaim).where(MarketClaim.tenant_id == t.id).order_by(MarketClaim.created_at.desc()).limit(50))).scalars().all()
        rows = await market_bookings(s, t.id, 100)
    return {"status": row[0], "slug": row[1], "fee_percent": f"{Decimal(row[2]):.2f}", "blurb": row[3], "pay_info": row[4],
            "dues": dues_dict(d) if d else {"accrued": "0.00", "claimed": "0.00", "paid": "0.00", "unclaimed": "0.00", "outstanding": "0.00", "bookings": 0},
            "claims": [claim_dict(c) for c in claims], "bookings": rows}


@router.get("/me", summary="Marketplace status, fee, dues and bookings of this business")
async def me(ctx: TenantContext = Depends(authorize("business:manage"))):
    return await _state(ctx)


@router.post("/me/join", summary="Ask to be listed on Trip Sajao (or change what guests see)")
async def join(body: JoinIn, ctx: TenantContext = Depends(authorize("business:manage"))):
    async with PlatformSession() as s:
        row = (await s.execute(text("SELECT market_status, market_slug, name FROM tenants WHERE id = :i"), {"i": ctx.tenant.id})).one()
        if row[0] == "SUSPENDED":
            raise HTTPException(409, "Trip Sajao has paused your listing. Please contact us.")
        slug = row[1] or await unique_slug(s, row[2], ctx.tenant.id)
        status = row[0] if row[0] in ("PENDING", "APPROVED") else "PENDING"
        await s.execute(text("""UPDATE tenants SET market_status = :st, market_slug = :sl, market_blurb = :b, market_pay_info = :p,
                                market_requested_at = CASE WHEN CAST(:req AS boolean) THEN now() ELSE market_requested_at END WHERE id = :i"""),
                        {"st": status, "req": status == "PENDING" and row[0] != "PENDING", "sl": slug, "b": (body.blurb or "").strip() or None, "p": body.pay_info.strip(), "i": ctx.tenant.id})
        await s.commit()
    return await _state(ctx)


@router.post("/me/leave", summary="Stop being listed on Trip Sajao (existing bookings stay as they are)")
async def leave(ctx: TenantContext = Depends(authorize("business:manage"))):
    async with PlatformSession() as s:
        await s.execute(text("UPDATE tenants SET market_status = 'NONE' WHERE id = :i AND market_status IN ('PENDING','APPROVED')"), {"i": ctx.tenant.id})
        await s.commit()
    return await _state(ctx)


@router.post("/bookings/{booking_id}/reject-payment", summary="The guest's payment is wrong or missing; the guest gets time to send it again")
async def reject_payment(booking_id: UUID, body: RejectIn, ctx: TenantContext = Depends(authorize("bookings:manage"))):
    b = (await ctx.session.execute(select(Booking).where(Booking.id == booking_id, Booking.tenant_id == ctx.tenant.id).with_for_update())).scalar_one_or_none()
    if b is None or b.source != "MARKETPLACE":
        raise HTTPException(404, "Booking not found")
    if not b.guest_payment_json or b.guest_payment_json.get("status") != "SUBMITTED":
        raise HTTPException(409, "There is no payment waiting to be checked")
    b.guest_payment_json = {**b.guest_payment_json, "status": "REJECTED", "reason": body.reason, "decided_at": datetime.now(timezone.utc).isoformat()}
    if b.status.value == "HOLD":
        await ctx.session.execute(text("UPDATE bookings SET hold_expires_at = clock_timestamp() + make_interval(secs => :s) WHERE id = :i"), {"s": MARKET_HOLD_SECONDS, "i": b.id})
    await ctx.session.flush()
    try:
        await get_redis().set(hold_key(ctx.tenant.id, b.id), "1", ex=MARKET_HOLD_SECONDS)
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True}
