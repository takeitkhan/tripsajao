from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORMModel


class AccountSignup(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    phone: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=200)
    about: str | None = Field(default=None, max_length=1000, description="Who you are and how you sell")


class AccountLogin(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class AccountRefresh(BaseModel):
    refresh_token: str


class AccountOut(ORMModel):
    id: UUID
    name: str
    email: str
    phone: str | None = None
    company: str | None = None
    about: str | None = None


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=200)
    phone: str | None = Field(default=None, max_length=40)
    company: str | None = Field(default=None, max_length=200)
    about: str | None = Field(default=None, max_length=1000)


class AccountTokens(BaseModel):
    access_token: str
    refresh_token: str
    expires_in: int
    account: AccountOut


class ApplyBody(BaseModel):
    property_id: UUID
    message: str | None = Field(default=None, max_length=1000)


class ApplicationOut(BaseModel):
    id: UUID
    status: str
    message: str | None = None
    property_id: UUID
    property_name: str | None = None
    city: str | None = None
    agency: str | None = None
    agency_domain: str | None = None
    commission_type: str | None = None
    commission_value: Decimal | None = None
    reject_reason: str | None = None
    created_at: datetime
    decided_at: datetime | None = None
    applicant: dict | None = None            # shown to the owner only
    short_link: str | None = None            # shown to the partner once approved (the agency's own website)
    market_link: str | None = None           # the same partner on tripsajao.com, when the agency is on the marketplace


class Approve(BaseModel):
    commission_type: Literal["PERCENT", "FLAT"]
    commission_value: Decimal = Field(ge=0, le=10000000)


class Reject(BaseModel):
    reason: str | None = Field(default=None, max_length=300)
