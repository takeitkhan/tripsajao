"""Super admin: requests from businesses for a website, a module or the mobile app."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import text

from app.core.platform_deps import PlatformCtx, get_platform_ctx
from app.services.platform import audit

router = APIRouter(prefix="/platform/service-requests", tags=["platform"], include_in_schema=False)


class Reply(BaseModel):
    status: str | None = Field(default=None, pattern="^(NEW|IN_PROGRESS|DONE|CANCELLED)$")
    platform_note: str | None = Field(default=None, max_length=1000)


@router.get("", summary="All service requests")
async def list_requests(status: str | None = Query(None, pattern="^(NEW|IN_PROGRESS|DONE|CANCELLED)$"), limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0),
                        ctx: PlatformCtx = Depends(get_platform_ctx)):
    args = {"s": status, "lim": limit, "off": offset}
    total = (await ctx.session.execute(text("SELECT count(*) FROM service_requests WHERE (CAST(:s AS text) IS NULL OR status = :s)"), args)).scalar_one()
    rows = (await ctx.session.execute(text("""
        SELECT r.id, r.kind, r.status, r.contact_name, r.contact_phone, r.contact_email, r.details_json, r.price_one_time, r.price_yearly, r.platform_note, r.created_at, r.updated_at,
               t.id AS tenant_id, t.name AS agency, t.domain
        FROM service_requests r JOIN tenants t ON t.id = r.tenant_id WHERE (CAST(:s AS text) IS NULL OR r.status = :s)
        ORDER BY (r.status = 'NEW') DESC, (r.status = 'IN_PROGRESS') DESC, r.created_at DESC LIMIT :lim OFFSET :off"""), args)).mappings().all()
    return {"total": total, "items": [dict(r) for r in rows]}


@router.patch("/{request_id}", summary="Change the status or write a reply the business will see")
async def reply(request_id: UUID, body: Reply, ctx: PlatformCtx = Depends(get_platform_ctx)):
    sent = body.model_fields_set
    if not sent:
        raise HTTPException(422, "Nothing to change.")
    sets, args = [], {"i": request_id}
    if "status" in sent and body.status:
        sets.append("status = :st"); args["st"] = body.status
    if "platform_note" in sent:
        sets.append("platform_note = :pn"); args["pn"] = (body.platform_note or "").strip() or None
    row = (await ctx.session.execute(text(f"UPDATE service_requests SET {', '.join(sets)}, updated_at = now() WHERE id = :i RETURNING tenant_id, kind, status, (SELECT name FROM tenants WHERE id = service_requests.tenant_id) AS agency"), args)).mappings().first()
    if row is None:
        raise HTTPException(404, "Request not found")

    class _T:  # audit wants an object with id and name
        id, name = row["tenant_id"], row["agency"]
    await audit(ctx.session, ctx.admin.email, "service_request.update", admin_id=ctx.admin.id, tenant=_T, ip=ctx.ip, request_id=str(request_id), kind=row["kind"], status=row["status"])
    return {"ok": True}
