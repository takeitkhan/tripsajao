"""Super admin: who sells on Trip Sajao, the fee each agency owes, and the claims raised to collect it."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, text

from app.core.platform_deps import PlatformCtx, get_platform_ctx
from app.models import MarketClaim, Tenant
from app.services import accounting as acct
from app.services.market import claim_dict, dues_dict, dues_for, market_bookings
from app.services.platform import audit
from app.services.pricing import q

router = APIRouter(prefix="/platform/market", tags=["platform"], include_in_schema=False)


class StatusIn(BaseModel):
    status: str = Field(pattern="^(APPROVED|SUSPENDED|NONE)$")
    fee_percent: Decimal | None = Field(default=None, ge=0, le=60, max_digits=5, decimal_places=2)
    reason: str | None = Field(default=None, max_length=300)


class ClaimIn(BaseModel):
    amount: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    note: str | None = Field(default=None, max_length=400)


class PaidIn(BaseModel):
    reference: str | None = Field(default=None, max_length=120)


async def _t(ctx: PlatformCtx, tid: UUID) -> Tenant:
    t = await ctx.session.get(Tenant, tid)
    if t is None:
        raise HTTPException(404, "Business not found")
    return t


def _row(t: Tenant, d) -> dict:
    return {"id": t.id, "name": t.name, "domain": t.domain, "status": t.status, "market_status": t.market_status, "slug": t.market_slug,
            "fee_percent": f"{Decimal(t.market_fee_percent):.2f}", "blurb": t.market_blurb, "pay_info": t.market_pay_info, "requested_at": t.market_requested_at,
            "dues": dues_dict(d) if d else None}


@router.get("", summary="Agencies that asked to sell on Trip Sajao, with what they owe")
async def overview(status: str | None = Query(None, pattern="^(PENDING|APPROVED|SUSPENDED)$"), ctx: PlatformCtx = Depends(get_platform_ctx)):
    stmt = select(Tenant).where(Tenant.market_status != "NONE")
    if status:
        stmt = stmt.where(Tenant.market_status == status)
    rows = (await ctx.session.execute(stmt.order_by(Tenant.market_requested_at.desc().nullslast(), Tenant.name))).scalars().all()
    dues = await dues_for(ctx.session, [t.id for t in rows]) if rows else {}
    tot = {k: sum((getattr(d, k) for d in dues.values()), Decimal(0)) for k in ("accrued", "claimed", "paid", "unclaimed", "outstanding")}
    return {"items": [_row(t, dues.get(t.id)) for t in rows], "totals": {k: str(q(v)) for k, v in tot.items()},
            "pending": sum(1 for t in rows if t.market_status == "PENDING")}


@router.get("/{tenant_id}", summary="One agency: dues, claims and its marketplace bookings")
async def detail(tenant_id: UUID, ctx: PlatformCtx = Depends(get_platform_ctx)):
    t = await _t(ctx, tenant_id)
    d = (await dues_for(ctx.session, [t.id])).get(t.id)
    claims = (await ctx.session.execute(select(MarketClaim).where(MarketClaim.tenant_id == t.id).order_by(MarketClaim.created_at.desc()))).scalars().all()
    return {**_row(t, d), "claims": [claim_dict(c) for c in claims], "bookings": await market_bookings(ctx.session, t.id)}


@router.post("/{tenant_id}/status", summary="Approve, suspend or remove an agency from the marketplace")
async def set_status(tenant_id: UUID, body: StatusIn, ctx: PlatformCtx = Depends(get_platform_ctx)):
    t = await _t(ctx, tenant_id)
    if t.market_status == "NONE" and body.status != "NONE":
        raise HTTPException(409, "This agency has not asked to join the marketplace.")
    if body.status == "APPROVED" and t.status != "ACTIVE":
        raise HTTPException(409, "Only active businesses can be approved.")
    if body.status == "APPROVED" and not (t.market_pay_info or "").strip():
        raise HTTPException(409, "The agency has not told guests where to send the money yet.")
    before = t.market_status
    t.market_status = body.status
    if body.fee_percent is not None:
        t.market_fee_percent = body.fee_percent
    await audit(ctx.session, ctx.admin.email, f"market.{body.status.lower()}", admin_id=ctx.admin.id, tenant=t, ip=ctx.ip, was=before,
                fee_percent=str(t.market_fee_percent), reason=body.reason)
    return _row(t, (await dues_for(ctx.session, [t.id])).get(t.id))


@router.post("/{tenant_id}/claims", status_code=201, summary="Ask the agency to pay the fee it owes (default: everything not yet claimed)")
async def raise_claim(tenant_id: UUID, body: ClaimIn, ctx: PlatformCtx = Depends(get_platform_ctx)):
    t = await _t(ctx, tenant_id)
    d = (await dues_for(ctx.session, [t.id])).get(t.id)
    free = d.unclaimed if d else Decimal(0)
    amount = q(body.amount) if body.amount is not None else free
    if amount <= 0:
        raise HTTPException(409, "There is nothing to claim right now.")
    if amount > free:
        raise HTTPException(422, f"The agency has only {free} that has not been claimed yet.")
    cur = (t.settings_json or {}).get("company", {}).get("currency", "BDT") if isinstance(t.settings_json, dict) else "BDT"
    c = MarketClaim(tenant_id=t.id, amount=amount, currency=cur if isinstance(cur, str) and len(cur) == 3 else "BDT", note=body.note, created_by=ctx.admin.email)
    ctx.session.add(c)
    await ctx.session.flush()
    await audit(ctx.session, ctx.admin.email, "market.claim", admin_id=ctx.admin.id, tenant=t, ip=ctx.ip, amount=str(amount))
    return claim_dict(c)


async def _claim(ctx: PlatformCtx, cid: UUID) -> MarketClaim:
    c = await ctx.session.get(MarketClaim, cid)
    if c is None:
        raise HTTPException(404, "Claim not found")
    return c


@router.post("/claims/{claim_id}/paid", summary="The agency paid this claim")
async def mark_paid(claim_id: UUID, body: PaidIn, ctx: PlatformCtx = Depends(get_platform_ctx)):
    c = await _claim(ctx, claim_id)
    if c.status != "OPEN":
        raise HTTPException(409, f"This claim is already {c.status.lower()}.")
    c.status, c.paid_at, c.reference = "PAID", datetime.now(timezone.utc), body.reference
    tenant = await ctx.session.get(Tenant, c.tenant_id)
    if tenant is not None:
        await acct.safely(ctx.session, f"claim {c.id}", lambda: acct.post_market_claim(ctx.session, tenant, c.id, c.amount, c.paid_at, c.currency, c.reference))
    await audit(ctx.session, ctx.admin.email, "market.claim_paid", admin_id=ctx.admin.id, ip=ctx.ip, claim=str(c.id), amount=str(c.amount), tenant_id=str(c.tenant_id))
    return claim_dict(c)


@router.post("/claims/{claim_id}/cancel", summary="Withdraw a claim (the amount becomes claimable again)")
async def cancel_claim(claim_id: UUID, ctx: PlatformCtx = Depends(get_platform_ctx)):
    c = await _claim(ctx, claim_id)
    if c.status != "OPEN":
        raise HTTPException(409, f"This claim is already {c.status.lower()}.")
    c.status = "CANCELLED"
    await audit(ctx.session, ctx.admin.email, "market.claim_cancelled", admin_id=ctx.admin.id, ip=ctx.ip, claim=str(c.id), tenant_id=str(c.tenant_id))
    return claim_dict(c)
