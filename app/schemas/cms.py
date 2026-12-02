from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import CMSStatus, CMSType
from app.schemas.common import ORMModel
from app.schemas.inventory import MediaItem


class BlogPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    body_markdown: str
    excerpt: str | None = None
    cover_image: str | None = None
    tags: list[str] = []
    author: str | None = None


class EventPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    starts_at: datetime
    ends_at: datetime | None = None
    venue: str | None = None
    description: str | None = None
    cover_image: str | None = None
    registration_url: str | None = None


class GalleryPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    items: list[MediaItem] = Field(min_length=1, max_length=500)


class PagePayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    body_markdown: str
    seo_title: str | None = None
    seo_description: str | None = None


class AnnouncementPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    message: str
    severity: Literal["info", "warning", "critical"] = "info"
    starts_at: datetime | None = None
    ends_at: datetime | None = None


def _safe_url(v: str) -> str:
    v = v.strip()
    if not v or not (v.startswith(("/", "#", "http://", "https://", "mailto:", "tel:"))):
        raise ValueError("The address must start with /, #, https://, mailto: or tel:")
    return v


class MenuLeaf(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=80)
    url: str = Field(max_length=500)
    new_tab: bool = False

    @field_validator("url")
    @classmethod
    def _url(cls, v: str) -> str:
        return _safe_url(v)


class MenuItem(MenuLeaf):
    children: list[MenuLeaf] = Field(default=[], max_length=20, description="Sub-links shown under this item")


class MenuPayload(BaseModel):
    model_config = ConfigDict(extra="allow")
    position: Literal["main", "footer", "other"] = Field(default="main", description="Where your website shows it: the top menu, a footer column, or somewhere else")
    items: list[MenuItem] = Field(default=[], max_length=60, description="Links in order")


PAYLOAD_MODELS: dict[CMSType, type[BaseModel]] = {
    CMSType.BLOG: BlogPayload, CMSType.EVENT: EventPayload, CMSType.GALLERY: GalleryPayload,
    CMSType.PAGE: PagePayload, CMSType.ANNOUNCEMENT: AnnouncementPayload, CMSType.MENU: MenuPayload,
}


class CMSCreate(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=150)
    status: CMSStatus = CMSStatus.DRAFT
    payload: dict[str, Any]
    model_config = ConfigDict(json_schema_extra={"example": {
        "title": "Monsoon Getaway Offer", "status": "PUBLISHED",
        "payload": {"body_markdown": "# 20% off all cabins in July", "tags": ["offer"]}}})


class CMSUpdate(BaseModel):
    title: str | None = None
    slug: str | None = Field(default=None, pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=150)
    status: CMSStatus | None = None
    payload: dict[str, Any] | None = None


class CMSOut(ORMModel):
    id: UUID
    content_type: CMSType
    slug: str
    title: str
    status: CMSStatus
    payload: dict[str, Any] = Field(validation_alias="payload_json")
    published_at: datetime | None
    updated_at: datetime


class CompanyInfo(BaseModel):
    name: str | None = None
    tagline: str | None = None
    logo_url: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    social: dict[str, str] = {}
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    timezone: str | None = None
