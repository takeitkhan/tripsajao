"""Guest reviews: see what guests wrote, reply in public, hide one that breaks the rules. Guests write them from the marketplace booking page."""
from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from app.core.deps import TenantContext, authorize, get_or_404
from app.models import Booking, EventBooking, Property, Review, TourEvent
from app.schemas.common import ORMModel

router = APIRouter(prefix="/reviews", tags=["reviews"])
BADGE_AT = 20       # a place or trip with this many published reviews gets the "Reviewed by 20+ guests" sticker


class ReviewOut(ORMModel):
    id: UUID
    kind: str = Field(description="PROPERTY or EVENT")
    target_id: UUID
    target_name: str
    booking_ref: Optional[str] = None
    rating: int
    comment: Optional[str] = None
    guest_name: Optional[str] = None
    status: str = Field(description="PUBLISHED or HIDDEN")
    hidden_reason: Optional[str] = None
    reply: Optional[str] = None
    replied_at: Optional[datetime] = None
    created_at: datetime


class ReviewPage(BaseModel):
    items: list[ReviewOut]
    total: int
    limit: int
    offset: int


class ReplyIn(BaseModel):
    reply: str = Field(min_length=1, max_length=1000, description="Shown publicly under the review. Send an empty-looking reply to remove it with DELETE")


class HideIn(BaseModel):
    status: Literal["PUBLISHED", "HIDDEN"]
    reason: Optional[str] = Field(default=None, max_length=300, description="Why it is hidden (only you see this)")


class Standing(BaseModel):
    kind: str
    id: UUID
    name: str
    average: Optional[float]
    count: int
    badge: bool = Field(description="True once the place or trip has 20 or more published reviews")


class Overview(BaseModel):
    average: Optional[float]
    count: int
    hidden: int
    badge_at: int = BADGE_AT
    places: list[Standing]


async def _out(ctx: TenantContext, rows: list[Review]) -> list[ReviewOut]:
    s, t = ctx.session, ctx.tenant.id
    props = {i: n for i, n in (await s.execute(select(Property.id, Property.name).where(Property.tenant_id == t))).all()}
    events = {i: n for i, n in (await s.execute(select(TourEvent.id, TourEvent.title).where(TourEvent.tenant_id == t))).all()}
    bk = {i: r for i, r in (await s.execute(select(Booking.id, Booking.booking_ref).where(Booking.id.in_([r.booking_id for r in rows if r.booking_id] or [UUID(int=0)])))).all()}
    eb = {i: r for i, r in (await s.execute(select(EventBooking.id, EventBooking.booking_ref).where(EventBooking.id.in_([r.event_booking_id for r in rows if r.event_booking_id] or [UUID(int=0)])))).all()}
    out = []
    for r in rows:
        tid = r.property_id or r.event_id
        out.append(ReviewOut(id=r.id, kind=r.kind, target_id=tid, target_name=(props if r.kind == "PROPERTY" else events).get(tid, "Removed"),
                             booking_ref=bk.get(r.booking_id) or eb.get(r.event_booking_id), rating=r.rating, comment=r.comment, guest_name=r.guest_name, status=r.status,
                             hidden_reason=r.hidden_reason, reply=r.reply, replied_at=r.replied_at, created_at=r.created_at))
    return out


@router.get("", response_model=ReviewPage, summary="List reviews")
async def list_reviews(kind: Optional[Literal["PROPERTY", "EVENT"]] = None, status: Optional[Literal["PUBLISHED", "HIDDEN"]] = None, rating: Optional[int] = Query(None, ge=1, le=5),
                       unanswered: bool = False, limit: int = Query(25, ge=1, le=100), offset: int = Query(0, ge=0), ctx: TenantContext = Depends(authorize("reviews:read"))):
    stmt = select(Review).where(Review.tenant_id == ctx.tenant.id)
    if kind:
        stmt = stmt.where(Review.kind == kind)
    if status:
        stmt = stmt.where(Review.status == status)
    if rating:
        stmt = stmt.where(Review.rating == rating)
    if unanswered:
        stmt = stmt.where(Review.reply.is_(None))
    total = (await ctx.session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = list((await ctx.session.execute(stmt.order_by(Review.created_at.desc()).limit(limit).offset(offset))).scalars())
    return ReviewPage(items=await _out(ctx, rows), total=total, limit=limit, offset=offset)


@router.get("/overview", response_model=Overview, summary="Average rating, and how each property and trip stands")
async def overview(ctx: TenantContext = Depends(authorize("reviews:read"))):
    s, t = ctx.session, ctx.tenant.id
    rows = (await s.execute(select(Review.kind, Review.property_id, Review.event_id, func.avg(Review.rating), func.count()).where(Review.tenant_id == t, Review.status == "PUBLISHED")
                            .group_by(Review.kind, Review.property_id, Review.event_id))).all()
    props = {i: n for i, n in (await s.execute(select(Property.id, Property.name).where(Property.tenant_id == t))).all()}
    events = {i: n for i, n in (await s.execute(select(TourEvent.id, TourEvent.title).where(TourEvent.tenant_id == t))).all()}
    places, total, weight = [], 0, 0.0
    for kind, pid, eid, avg, n in rows:
        tid = pid or eid
        places.append(Standing(kind=kind, id=tid, name=(props if kind == "PROPERTY" else events).get(tid, "Removed"), average=round(float(avg), 1), count=n, badge=n >= BADGE_AT))
        total += n
        weight += float(avg) * n
    hidden = (await s.execute(select(func.count()).select_from(Review).where(Review.tenant_id == t, Review.status == "HIDDEN"))).scalar_one()
    places.sort(key=lambda p: (-p.count, p.name))
    return Overview(average=round(weight / total, 1) if total else None, count=total, hidden=hidden, places=places)


@router.post("/{review_id}/reply", response_model=ReviewOut, summary="Reply in public to a review")
async def reply(review_id: UUID, body: ReplyIn, ctx: TenantContext = Depends(authorize("reviews:write"))):
    r = await get_or_404(ctx, Review, review_id, "Review")
    r.reply, r.replied_at = body.reply.strip(), datetime.now(timezone.utc)
    await ctx.session.flush()
    return (await _out(ctx, [r]))[0]


@router.delete("/{review_id}/reply", response_model=ReviewOut, summary="Remove your reply")
async def remove_reply(review_id: UUID, ctx: TenantContext = Depends(authorize("reviews:write"))):
    r = await get_or_404(ctx, Review, review_id, "Review")
    r.reply, r.replied_at = None, None
    await ctx.session.flush()
    return (await _out(ctx, [r]))[0]


@router.patch("/{review_id}", response_model=ReviewOut, summary="Hide or show a review",
              description="Hide one that is abusive or not about the stay. Hidden reviews stop counting towards the rating and the 20-review sticker.")
async def set_status(review_id: UUID, body: HideIn, ctx: TenantContext = Depends(authorize("reviews:write"))):
    r = await get_or_404(ctx, Review, review_id, "Review")
    r.status = body.status
    r.hidden_reason = (body.reason or "").strip() or None if body.status == "HIDDEN" else None
    await ctx.session.flush()
    return (await _out(ctx, [r]))[0]
