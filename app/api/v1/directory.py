"""Properties other businesses have opened to partners. An Agency Partner reads this to choose what to ask for."""
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query

from app.core.deps import TenantContext, authorize
from app.services import directory as svc

router = APIRouter(prefix="/directory", tags=["directory"])


@router.get("/properties", summary="Properties open to partners, from every business (not your own)",
            description="Name, place, photo, verified sticker, reviews, and each room type with its rates. `agreement` is your current agreement with that owner (REQUESTED, ACTIVE ...) or null. To ask to sell, call `POST /channel/agreements/request` with the owner's `agency_domain` and the property ids.")
async def properties(q: Optional[str] = Query(None, max_length=80), kind: Optional[Literal["resort", "hotel", "houseboat"]] = None, limit: int = Query(40, ge=1, le=100), offset: int = Query(0, ge=0),
                     ctx: TenantContext = Depends(authorize("channel:read"))):
    return await svc.open_properties(exclude_tenant=ctx.tenant.id, q=q, kind=kind, limit=limit, offset=offset, viewer_tenant=ctx.tenant.id)
