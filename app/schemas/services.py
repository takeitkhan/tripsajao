from datetime import datetime
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel

Kind = Literal["WEBSITE_LAUNCH", "WEBSITE_CUSTOM", "MODULE", "MOBILE_APP"]


class CatalogItem(BaseModel):
    kind: Kind
    one_time: Decimal
    yearly: Decimal | None = None
    starting_from: bool = False


class RequestCreate(BaseModel):
    kind: Kind
    contact_name: str = Field(min_length=2, max_length=200)
    contact_phone: str = Field(min_length=6, max_length=40)
    contact_email: EmailStr | None = None
    domain: str | None = Field(default=None, max_length=200, description="The domain you want, or the one you own")
    template: str | None = Field(default=None, max_length=200, description="Website Launch: the template you like")
    notes: str | None = Field(default=None, max_length=3000, description="What you need. For a module, describe it; for an app, say what it should do")


class RequestOut(ORMModel):
    id: UUID
    kind: Kind
    status: str
    contact_name: str
    contact_phone: str
    contact_email: str | None = None
    details_json: dict[str, Any] = {}
    price_one_time: Decimal
    price_yearly: Decimal | None = None
    platform_note: str | None = None
    created_at: datetime
    updated_at: datetime | None = None
