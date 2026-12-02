"""Reviews by real guests: only someone with a confirmed, finished booking (room stay or event) can leave one, once per booking."""
import uuid
from datetime import datetime
from typing import Optional

from sqlalchemy import CheckConstraint, Index, SmallInteger, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TZ, created_col, pk, tenant_fk


class Review(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="rating_range"),
        CheckConstraint("kind IN ('PROPERTY','EVENT')", name="kind_valid"),
        CheckConstraint("status IN ('PUBLISHED','HIDDEN')", name="status_valid"),
        CheckConstraint("(kind = 'PROPERTY' AND property_id IS NOT NULL AND event_id IS NULL) OR (kind = 'EVENT' AND event_id IS NOT NULL AND property_id IS NULL)", name="one_target"),
        UniqueConstraint("booking_id", name="uq_reviews_booking"),
        UniqueConstraint("event_booking_id", name="uq_reviews_event_booking"),
        Index("ix_reviews_property", "property_id", "status"),
        Index("ix_reviews_event", "event_id", "status"),
    )

    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = tenant_fk()
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    property_id: Mapped[Optional[uuid.UUID]] = mapped_column()
    event_id: Mapped[Optional[uuid.UUID]] = mapped_column()
    booking_id: Mapped[Optional[uuid.UUID]] = mapped_column()
    event_booking_id: Mapped[Optional[uuid.UUID]] = mapped_column()
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    comment: Mapped[Optional[str]] = mapped_column(String(2000))
    guest_name: Mapped[Optional[str]] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="PUBLISHED", server_default=text("'PUBLISHED'"))
    hidden_reason: Mapped[Optional[str]] = mapped_column(String(300))
    reply: Mapped[Optional[str]] = mapped_column(String(1000))
    replied_at: Mapped[Optional[datetime]] = mapped_column(TZ)
    created_at: Mapped[datetime] = created_col()
