"""Owner side of the partner hub: read the applications for your properties, approve with a commission, or decline."""
import secrets
import string
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, text

from app.core.db import PlatformSession
from app.core.deps import TenantContext, authorize, get_or_404
from app.models import CommissionType, Partner, PartnerApplication, PartnerProperty, PartnerType
from app.schemas.partner_hub import ApplicationOut, Approve, Reject
from app.services.limits import enforce

router = APIRouter(prefix="/partner-applications", tags=["partners"])
_ALPHABET = string.ascii_letters + string.digits


async def _rows(ctx: TenantContext, status_: str | None, app_id: UUID | None = None) -> list[ApplicationOut]:
    rows = (await ctx.session.execute(text("""
        SELECT a.id, a.status, a.message, a.property_id, a.commission_type, a.commission_value, a.reject_reason, a.created_at, a.decided_at, a.applicant_json AS applicant,
               p.name AS property_name, p.city
        FROM partner_applications a JOIN properties p ON p.id = a.property_id AND p.tenant_id = a.tenant_id
        WHERE a.tenant_id = :t AND (CAST(:s AS text) IS NULL OR a.status = :s) AND (CAST(:i AS uuid) IS NULL OR a.id = :i)
        ORDER BY (a.status = 'PENDING') DESC, a.created_at DESC LIMIT 200"""), {"t": ctx.tenant.id, "s": status_, "i": app_id})).mappings().all()
    return [ApplicationOut(**r) for r in rows]


@router.get("", response_model=list[ApplicationOut], summary="Applications from B2B partners for your properties")
async def list_applications(status: str | None = Query(None, pattern="^(PENDING|APPROVED|REJECTED|WITHDRAWN)$"), ctx: TenantContext = Depends(authorize("partners:read"))):
    return await _rows(ctx, status)


async def _partner_for(ctx: TenantContext, a: PartnerApplication) -> Partner:
    existing = (await ctx.session.execute(select(Partner).where(Partner.tenant_id == ctx.tenant.id, Partner.account_id == a.account_id))).scalar_one_or_none()
    if existing:
        if not existing.is_active:
            raise HTTPException(409, "This partner is switched off. Switch them on first on the B2B Partners page.")
        return existing
    async with PlatformSession() as ps:         # the password hash lives in the hub, which a business can never read
        row = (await ps.execute(text("SELECT name, email, password_hash FROM partner_accounts WHERE id = :a AND is_active"), {"a": a.account_id})).first()
    if row is None:
        raise HTTPException(409, "This partner account is no longer active.")
    name, email, pw = row
    if (await ctx.session.execute(select(Partner.id).where(Partner.tenant_id == ctx.tenant.id, Partner.email == email.lower()))).first():
        raise HTTPException(409, f"You already have a partner with the email {email}. Change or remove it first, then approve again.")
    await enforce(ctx, "max_partners", Partner)
    code = None
    for _ in range(8):
        cand = "".join(secrets.choice(_ALPHABET) for _ in range(6))
        if not (await ctx.session.execute(select(Partner.id).where(Partner.vanity_code == cand))).first():
            code = cand
            break
    if code is None:
        raise HTTPException(503, "Try again in a moment.")
    p = Partner(tenant_id=ctx.tenant.id, name=name, email=email.lower(), password_hash=pw, partner_type=PartnerType.B2B,
                commission_type=CommissionType.PERCENT, commission_value=0, vanity_code=code, account_id=a.account_id)
    ctx.session.add(p)
    await ctx.session.flush()
    return p


@router.post("/{app_id}/approve", response_model=ApplicationOut, summary="Approve and set the commission for this property")
async def approve(app_id: UUID, body: Approve, ctx: TenantContext = Depends(authorize("partners:write"))):
    a = await get_or_404(ctx, PartnerApplication, app_id, "Application")
    if a.status != "PENDING":
        raise HTTPException(409, "This application has already been decided.")
    if body.commission_type == "PERCENT" and body.commission_value > 100:
        raise HTTPException(422, "A percent commission cannot be more than 100.")
    partner = await _partner_for(ctx, a)
    prop_ok = (await ctx.session.execute(text("SELECT 1 FROM properties WHERE id = :p AND tenant_id = :t AND is_active AND NOT is_rate_card"), {"p": a.property_id, "t": ctx.tenant.id})).first()
    if not prop_ok:
        raise HTTPException(409, "This property is no longer available.")
    pp = (await ctx.session.execute(select(PartnerProperty).where(PartnerProperty.partner_id == partner.id, PartnerProperty.property_id == a.property_id))).scalar_one_or_none()
    if pp:
        pp.commission_type, pp.commission_value = body.commission_type, body.commission_value
    else:
        ctx.session.add(PartnerProperty(tenant_id=ctx.tenant.id, partner_id=partner.id, property_id=a.property_id, commission_type=body.commission_type, commission_value=body.commission_value))
    a.status, a.commission_type, a.commission_value = "APPROVED", body.commission_type, body.commission_value
    a.partner_id, a.decided_at, a.reject_reason = partner.id, datetime.now(timezone.utc), None
    await ctx.session.flush()
    return (await _rows(ctx, None, a.id))[0]


@router.post("/{app_id}/reject", response_model=ApplicationOut, summary="Decline an application")
async def reject(app_id: UUID, body: Reject, ctx: TenantContext = Depends(authorize("partners:write"))):
    a = await get_or_404(ctx, PartnerApplication, app_id, "Application")
    if a.status != "PENDING":
        raise HTTPException(409, "This application has already been decided.")
    a.status, a.reject_reason, a.decided_at = "REJECTED", (body.reason or None), datetime.now(timezone.utc)
    await ctx.session.flush()
    return (await _rows(ctx, None, a.id))[0]


@router.delete("/{app_id}/access", status_code=204, summary="Stop a partner selling an approved property")
async def stop_selling(app_id: UUID, ctx: TenantContext = Depends(authorize("partners:write"))):
    """Earlier bookings and their commission stay as they are; only new sales stop."""
    a = await get_or_404(ctx, PartnerApplication, app_id, "Application")
    if a.status != "APPROVED":
        raise HTTPException(409, "Only an approved partner can be stopped.")
    await ctx.session.execute(text("DELETE FROM partner_properties WHERE partner_id = :p AND property_id = :q AND tenant_id = :t"), {"p": a.partner_id, "q": a.property_id, "t": ctx.tenant.id})
    a.status, a.decided_at = "WITHDRAWN", datetime.now(timezone.utc)
