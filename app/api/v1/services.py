"""Ask us to build something: a website, an extra module, or the mobile app. We answer from the super admin console."""
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select

from app.core.constants import SERVICE_CATALOG
from app.core.deps import TenantContext, authorize, get_or_404, persist
from app.models.services import ServiceRequest
from app.schemas.services import CatalogItem, RequestCreate, RequestOut
from app.services.market import limit

router = APIRouter(prefix="/services", tags=["services"])


@router.get("/catalog", response_model=list[CatalogItem], summary="What we build and the price of each")
async def catalog(ctx: TenantContext = Depends(authorize("business:manage"))):
    return [CatalogItem(kind=k, one_time=v["one_time"], yearly=v["yearly"], starting_from=v["from"]) for k, v in SERVICE_CATALOG.items()]


@router.get("/requests", response_model=list[RequestOut], summary="Your requests and our replies")
async def my_requests(ctx: TenantContext = Depends(authorize("business:manage"))):
    rows = await ctx.session.execute(select(ServiceRequest).where(ServiceRequest.tenant_id == ctx.tenant.id).order_by(ServiceRequest.created_at.desc()).limit(100))
    return rows.scalars().all()


@router.post("/requests", response_model=RequestOut, status_code=201, summary="Ask us to build it")
async def create_request(body: RequestCreate, request: Request, ctx: TenantContext = Depends(authorize("business:manage"))):
    await limit(request, "svcreq", 10, 3600)
    price = SERVICE_CATALOG[body.kind]
    open_same = (await ctx.session.execute(select(ServiceRequest.id).where(
        ServiceRequest.tenant_id == ctx.tenant.id, ServiceRequest.kind == body.kind, ServiceRequest.status.in_(("NEW", "IN_PROGRESS"))))).first()
    if open_same and body.kind != "MODULE":
        raise HTTPException(409, "You already have an open request for this. We will contact you soon.")
    details = {k: v for k, v in {"domain": body.domain, "template": body.template, "notes": body.notes}.items() if v}
    r = ServiceRequest(tenant_id=ctx.tenant.id, kind=body.kind, contact_name=body.contact_name.strip(), contact_phone=body.contact_phone.strip(),
                       contact_email=body.contact_email, details_json=details, price_one_time=Decimal(price["one_time"]),
                       price_yearly=Decimal(price["yearly"]) if price["yearly"] else None)
    return await persist(ctx.session, r)


@router.post("/requests/{request_id}/cancel", response_model=RequestOut, summary="Cancel a request we have not started")
async def cancel(request_id: UUID, ctx: TenantContext = Depends(authorize("business:manage"))):
    r = await get_or_404(ctx, ServiceRequest, request_id, "Request")
    if r.status != "NEW":
        raise HTTPException(409, "We have already started on this. Ask us to stop.")
    r.status, r.updated_at = "CANCELLED", datetime.now(timezone.utc)
    await ctx.session.flush()
    return r
