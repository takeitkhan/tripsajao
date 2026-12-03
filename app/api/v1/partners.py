import secrets
import string
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select, text

from app.services.limits import enforce
from app.core.account_deps import AccountCtx
from app.core.db import PlatformSession
from app.models import PartnerAccount
from app.schemas.partner_hub import ApplicationOut, ApplyBody
from app.services.market import limit as rate_limit
from app.core.config import settings
from app.core.deps import TenantContext, authorize, get_or_404, paginate, persist
from app.core.security import hash_password
from app.models import Booking, BookingStatus, LedgerType, Partner, PartnerLedger
from app.schemas.common import Page, Pagination
from app.schemas.partner import (LedgerEntryOut, LedgerStatement, PartnerBookingOut, PartnerCreate, PartnerDashboard,
                                 PartnerOut, PartnerUpdate)
from app.services.ledger import ledger_totals, reserved_for_payouts
from app.services.pricing import ZERO, q

router = APIRouter(prefix="/partners", tags=["partners"])
_ALPHABET = string.ascii_letters + string.digits


def short_link(ctx: TenantContext, code: str) -> str:
    return f"https://{ctx.tenant.domain}/go/{code}"


def market_link(ctx: TenantContext, code: str) -> str | None:
    """The same link on the marketplace host - only when this agency is live on tripsajao.com."""
    t = ctx.tenant
    return f"https://{settings.market_host}/go/{code}" if getattr(t, "market_slug", None) and getattr(t, "market_status", "") == "APPROVED" else None


def _out(ctx: TenantContext, p: Partner) -> PartnerOut:
    out = PartnerOut.model_validate(p)
    out.short_link = short_link(ctx, p.vanity_code)
    out.market_link = market_link(ctx, p.vanity_code)
    return out


async def _statement(ctx: TenantContext, partner_id: UUID, pg: Pagination) -> LedgerStatement:
    credit, debit, balance = await ledger_totals(ctx.session, partner_id)
    reserved = await reserved_for_payouts(ctx.session, partner_id)
    rows = (await ctx.session.execute(select(PartnerLedger).where(PartnerLedger.partner_id == partner_id)
                                      .order_by(PartnerLedger.seq.desc()).limit(pg.limit).offset(pg.offset))).scalars().all()
    return LedgerStatement(partner_id=partner_id, total_credit=credit, total_debit=debit, closing_balance=balance,
                           reserved_for_payouts=reserved, available_for_payout=q(balance - reserved),
                           entries=[LedgerEntryOut.model_validate(r) for r in rows])


# ---------------- partner portal (JWT principal = partner) ----------------
async def _hub(ctx: TenantContext):
    """The signed-in partner's hub account, made from their partner login if they have none yet. Lets them apply to other businesses from this portal."""
    partner = await get_or_404(ctx, Partner, ctx.principal.partner_id, "Partner")
    ps = PlatformSession()
    try:
        acc = (await ps.execute(select(PartnerAccount).where(PartnerAccount.email == partner.email.lower()))).scalar_one_or_none()
        if acc is None:
            acc = PartnerAccount(name=partner.name, email=partner.email.lower(), password_hash=partner.password_hash)
            ps.add(acc)
            await ps.flush()
        elif not acc.is_active:
            raise HTTPException(403, "Your partner account is switched off.")
        return ps, AccountCtx(session=ps, account=acc)
    except BaseException:
        await ps.rollback(); await ps.close()
        raise


async def _done(ps, ok: bool = True):
    try:
        await (ps.commit() if ok else ps.rollback())
    finally:
        await ps.close()


@router.get("/me/properties", summary="Partner portal: properties open to partners, with my application status")
async def my_find(q: str | None = Query(None, max_length=80), kind: str | None = Query(None, max_length=12), limit_: int = Query(40, alias="limit", ge=1, le=100),
                  offset: int = Query(0, ge=0), ctx: TenantContext = Depends(authorize("partner:self"))):
    from app.api.v1.partner_hub import _properties
    ps, actx = await _hub(ctx)
    try:
        return await _properties(actx, q, kind, limit_, offset, exclude=ctx.tenant.id)
    finally:
        await _done(ps)


@router.get("/me/applications", response_model=list[ApplicationOut], summary="Partner portal: my applications to sell other businesses' properties")
async def my_applications(ctx: TenantContext = Depends(authorize("partner:self"))):
    from app.api.v1.partner_hub import _applications
    ps, actx = await _hub(ctx)
    try:
        return await _applications(actx)
    finally:
        await _done(ps)


@router.post("/me/applications", response_model=ApplicationOut, status_code=201, summary="Partner portal: apply to sell one property")
async def my_apply(body: ApplyBody, request: Request, ctx: TenantContext = Depends(authorize("partner:self"))):
    from app.api.v1.partner_hub import _apply
    await rate_limit(request, "hubapply", 40, 3600)
    ps, actx = await _hub(ctx)
    ok = False
    try:
        out = await _apply(body, actx)
        ok = True
        return out
    finally:
        await _done(ps, ok)


@router.delete("/me/applications/{app_id}", status_code=204, summary="Partner portal: withdraw a waiting application")
async def my_withdraw(app_id: UUID, ctx: TenantContext = Depends(authorize("partner:self"))):
    from app.api.v1.partner_hub import _withdraw
    ps, actx = await _hub(ctx)
    ok = False
    try:
        await _withdraw(app_id, actx)
        ok = True
    finally:
        await _done(ps, ok)


@router.get("/me/dashboard", response_model=PartnerDashboard, summary="Partner portal: sales, commission, balance")
async def my_dashboard(ctx: TenantContext = Depends(authorize("partner:self"))):
    pid = ctx.principal.partner_id
    partner = await get_or_404(ctx, Partner, pid, "Partner")
    count, gross = (await ctx.session.execute(select(func.count(), func.coalesce(func.sum(Booking.total_amount), 0)).where(
        Booking.partner_id == pid, Booking.status == BookingStatus.CONFIRMED))).one()
    credit, debit, balance = await ledger_totals(ctx.session, pid)
    paid_out = (await ctx.session.execute(select(func.coalesce(func.sum(PartnerLedger.debit), 0)).where(
        PartnerLedger.partner_id == pid, PartnerLedger.transaction_type == LedgerType.PAYOUT))).scalar_one()
    reserved = await reserved_for_payouts(ctx.session, pid)
    min_payout = Decimal(str(ctx.tenant.settings_json.get("min_payout", 1000)))
    props = [] if partner.account_id is not None else [{"name": n, "slug": sl} for n, sl in (await ctx.session.execute(text(
        "SELECT name, slug FROM properties WHERE tenant_id = :t AND is_active AND NOT is_rate_card ORDER BY name"), {"t": ctx.tenant.id})).all()]
    return PartnerDashboard(confirmed_bookings=count, gross_sales=q(Decimal(gross)), commission_earned=credit,
                            paid_out=q(Decimal(paid_out)), ledger_balance=balance, reserved_for_payouts=reserved,
                            available_for_payout=q(balance - reserved), min_payout=min_payout,
                            short_link=short_link(ctx, partner.vanity_code), market_link=market_link(ctx, partner.vanity_code), properties=props)


@router.get("/me/ledger", response_model=LedgerStatement, summary="Partner portal: ledger statement")
async def my_ledger(pg: Pagination = Depends(), ctx: TenantContext = Depends(authorize("partner:self"))):
    return await _statement(ctx, ctx.principal.partner_id, pg)


@router.get("/me/bookings", response_model=Page[PartnerBookingOut], summary="Partner portal: attributed bookings")
async def my_bookings(pg: Pagination = Depends(), ctx: TenantContext = Depends(authorize("partner:self"))):
    stmt = select(Booking).where(Booking.partner_id == ctx.principal.partner_id).order_by(Booking.created_at.desc())
    page = await paginate(ctx.session, stmt, pg)
    page["items"] = [PartnerBookingOut(booking_ref=b.booking_ref, check_in=b.check_in, check_out=b.check_out,
                                       total_amount=b.total_amount, paid_amount=b.paid_amount,
                                       commission_amount=b.commission_amount, status=b.status.value) for b in page["items"]]
    return page


# ---------------- tenant admin ----------------
@router.post("", response_model=PartnerOut, status_code=201, summary="Create partner (+ obfuscated short link)")
async def create_partner(body: PartnerCreate, ctx: TenantContext = Depends(authorize("partners:write"))):
    await enforce(ctx, "max_partners", Partner)
    code = body.vanity_code
    for _ in range(5):
        candidate = code or "".join(secrets.choice(_ALPHABET) for _ in range(6))
        taken = (await ctx.session.execute(select(Partner.id).where(Partner.vanity_code == candidate))).first()
        # NB: RLS hides other tenants' rows, so a stale pre-check is only a hint; the global UNIQUE constraint decides.
        if not taken:
            code = candidate
            break
        if body.vanity_code:
            raise HTTPException(409, "Vanity code already taken")
    partner = Partner(tenant_id=ctx.tenant.id, name=body.name, email=body.email.lower(),
                      password_hash=hash_password(body.password), partner_type=body.partner_type,
                      commission_type=body.commission_type, commission_value=body.commission_value, vanity_code=code)
    await persist(ctx.session, partner, "Partner email or vanity code already exists")
    return _out(ctx, partner)


@router.get("", response_model=Page[PartnerOut], summary="List partners")
async def list_partners(pg: Pagination = Depends(), ctx: TenantContext = Depends(authorize("partners:read"))):
    page = await paginate(ctx.session, select(Partner).where(Partner.tenant_id == ctx.tenant.id).order_by(Partner.name), pg)
    page["items"] = [_out(ctx, p) for p in page["items"]]
    return page


@router.get("/{partner_id}", response_model=PartnerOut, summary="Get partner")
async def get_partner(partner_id: UUID, ctx: TenantContext = Depends(authorize("partners:read"))):
    return _out(ctx, await get_or_404(ctx, Partner, partner_id, "Partner"))


@router.patch("/{partner_id}", response_model=PartnerOut, summary="Update commission settings / vanity code / status")
async def update_partner(partner_id: UUID, body: PartnerUpdate, ctx: TenantContext = Depends(authorize("partners:write"))):
    """Commission changes apply to FUTURE bookings only; existing bookings keep their snapshotted commission."""
    partner = await get_or_404(ctx, Partner, partner_id, "Partner")
    for k, v in body.model_dump(exclude_unset=True).items():
        setattr(partner, k, v)
    if partner.commission_type.value == "PERCENT" and partner.commission_value > 100:
        raise HTTPException(422, "percent commission cannot exceed 100")
    await persist(ctx.session, partner, "Vanity code already exists")
    return _out(ctx, partner)


@router.get("/{partner_id}/ledger", response_model=LedgerStatement, summary="Partner ledger statement (admin)")
async def partner_ledger(partner_id: UUID, pg: Pagination = Depends(), ctx: TenantContext = Depends(authorize("partners:read"))):
    await get_or_404(ctx, Partner, partner_id, "Partner")
    return await _statement(ctx, partner_id, pg)
