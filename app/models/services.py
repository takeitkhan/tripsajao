"""Orders for things we build for a business: a website, an extra module, a mobile app."""
import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any, Optional

from sqlalchemy import CheckConstraint, String, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Money, TZ, created_col, pk, tenant_fk


class ServiceRequest(Base):
    __tablename__ = "service_requests"
    __table_args__ = (
        CheckConstraint("kind IN ('WEBSITE_LAUNCH','WEBSITE_CUSTOM','MODULE','MOBILE_APP')", name="kind_valid"),
        CheckConstraint("status IN ('NEW','IN_PROGRESS','DONE','CANCELLED')", name="status_valid"),
    )

    id: Mapped[uuid.UUID] = pk()
    tenant_id: Mapped[uuid.UUID] = tenant_fk()
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(String(12), nullable=False, default="NEW", server_default=text("'NEW'"))
    contact_name: Mapped[str] = mapped_column(String(200), nullable=False)
    contact_phone: Mapped[str] = mapped_column(String(40), nullable=False)
    contact_email: Mapped[Optional[str]] = mapped_column(String(320))
    details_json: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    price_one_time: Mapped[Decimal] = mapped_column(Money, nullable=False)      # the listed price when they asked
    price_yearly: Mapped[Optional[Decimal]] = mapped_column(Money)
    platform_note: Mapped[Optional[str]] = mapped_column(String(1000))          # our reply, shown to the business
    created_at: Mapped[datetime] = created_col()
    updated_at: Mapped[Optional[datetime]] = mapped_column(TZ)
