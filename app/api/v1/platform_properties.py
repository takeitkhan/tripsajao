"""Super admin: every property on the platform, the verified sticker, and the switch that shows or hides it on tripsajao.com."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.platform_deps import PlatformCtx, get_platform_ctx
from app.services.platform import audit

router = APIRouter(prefix="/platform/properties", tags=["platform"], include_in_schema=False)


class PropertyFlags(BaseModel):
    verified: str | None = Field(default=None, pattern="^(TRIP_SAJAO|REFERRAL)$", description="Leave out to keep, send null to remove the sticker")
    verified_note: str | None = Field(default=None, max_length=300, description="For REFERRAL: who vouched for it")
    market_hidden: bool | None = None
    reason: str | None = Field(default=None, max_length=300, description="Why it is hidden")


_SELECT = """
    SELECT p.id, p.name, p.type, p.city, p.country, p.location, p.is_active, p.verified, p.verified_at, p.verified_note, p.market_hidden, p.market_hidden_reason,
           t.id AS tenant_id, t.name AS agency, t.market_status,
           (SELECT count(*) FROM units u WHERE u.property_id = p.id AND u.tenant_id = p.tenant_id AND u.is_active) AS units
    FROM properties p JOIN tenants t ON t.id = p.tenant_id"""


def _row(r) -> dict:
    return {"id": r["id"], "name": r["name"], "type": r["type"].lower() if isinstance(r["type"], str) else r["type"].value.lower(), "city": r["city"], "country": r["country"],
            "location": r["location"], "is_active": r["is_active"], "verified": r["verified"], "verified_at": r["verified_at"], "verified_note": r["verified_note"],
            "market_hidden": r["market_hidden"], "market_hidden_reason": r["market_hidden_reason"], "agency_id": r["tenant_id"], "agency": r["agency"],
            "market_status": r["market_status"], "units": r["units"],
            "on_marketplace": bool(r["is_active"] and not r["market_hidden"] and r["market_status"] == "APPROVED" and r["units"] > 0)}


@router.get("", summary="All properties of all businesses")
async def list_properties(q: str | None = Query(None, max_length=80), verified: str | None = Query(None, pattern="^(NONE|TRIP_SAJAO|REFERRAL)$"),
                          hidden: bool | None = None, limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0), ctx: PlatformCtx = Depends(get_platform_ctx)):
    where, args = ["TRUE"], {"limit": limit, "offset": offset}
    if q and q.strip():
        where.append("lower(p.name || ' ' || coalesce(p.city, '') || ' ' || coalesce(p.location, '') || ' ' || t.name) LIKE :like")
        args["like"] = f"%{q.strip().lower()}%"
    if verified == "NONE":
        where.append("p.verified IS NULL")
    elif verified:
        where.append("p.verified = :v")
        args["v"] = verified
    if hidden is not None:
        where.append("p.market_hidden = :h")
        args["h"] = hidden
    cond = " AND ".join(where)
    total = (await ctx.session.execute(text(f"SELECT count(*) FROM properties p JOIN tenants t ON t.id = p.tenant_id WHERE {cond}"), args)).scalar_one()
    rows = (await ctx.session.execute(text(f"{_SELECT} WHERE {cond} ORDER BY p.market_hidden DESC, t.name, p.name LIMIT :limit OFFSET :offset"), args)).mappings().all()
    return {"total": total, "items": [_row(r) for r in rows]}


@router.patch("/{property_id}", summary="Set the verified sticker or show or hide the property on the marketplace")
async def set_flags(property_id: UUID, body: PropertyFlags, ctx: PlatformCtx = Depends(get_platform_ctx)):
    cur = (await ctx.session.execute(text(f"{_SELECT} WHERE p.id = :i"), {"i": property_id})).mappings().first()
    if cur is None:
        raise HTTPException(404, "Property not found")
    sent = body.model_fields_set
    sets, args, changes = [], {"i": property_id}, {}
    if "verified" in sent:
        if body.verified == "REFERRAL" and not (body.verified_note or cur["verified_note"] or "").strip():
            raise HTTPException(422, "Write who vouched for this property.")
        sets.append("verified = CAST(:ver AS varchar), verified_at = CASE WHEN CAST(:ver AS varchar) IS NULL THEN NULL ELSE now() END")
        args["ver"] = body.verified
        changes["verified"] = body.verified
        if body.verified is None:
            sets.append("verified_note = NULL")
    if "verified_note" in sent and not ("verified" in sent and body.verified is None):
        sets.append("verified_note = :vnote")
        args["vnote"] = (body.verified_note or "").strip() or None
    if "market_hidden" in sent and body.market_hidden is not None:
        sets.append("market_hidden = :mh, market_hidden_reason = :mr")
        args["mh"], args["mr"] = body.market_hidden, ((body.reason or "").strip() or None) if body.market_hidden else None
        changes["market_hidden"] = body.market_hidden
        changes["reason"] = args["mr"]
    if not sets:
        raise HTTPException(422, "Nothing to change.")
    await ctx.session.execute(text(f"UPDATE properties SET {', '.join(sets)} WHERE id = :i"), args)
    class _T:  # audit wants an object with id and name
        id, name = cur["tenant_id"], cur["agency"]
    await audit(ctx.session, ctx.admin.email, "property.flags", admin_id=ctx.admin.id, tenant=_T, ip=ctx.ip, property=cur["name"], property_id=str(property_id), **changes)
    row = (await ctx.session.execute(text(f"{_SELECT} WHERE p.id = :i"), {"i": property_id})).mappings().first()
    return _row(row)
