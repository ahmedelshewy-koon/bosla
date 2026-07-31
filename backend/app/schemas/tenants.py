from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.core.constants import UserRole
from app.utils.country import country_by_code

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_PLATFORMS = {"ish7an", "salla", "zid", "shopify", "woocommerce", "custom"}


def _normalize_slug(value: str) -> str:
    value = value.strip().lower()
    if not _SLUG_RE.fullmatch(value):
        raise ValueError("slug must contain lowercase letters, numbers, and hyphens")
    return value


def _normalize_domain(value: str | None) -> str | None:
    if value is None or not value.strip():
        return None
    raw = value.strip().lower()
    parsed = urlsplit(raw if "://" in raw else f"//{raw}")
    if parsed.path not in ("", "/") or parsed.query or parsed.fragment or parsed.port:
        raise ValueError("domain must be a hostname without a path, query, or port")
    host = parsed.hostname
    if not host:
        raise ValueError("invalid domain")
    try:
        normalized = host.rstrip(".").encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise ValueError("invalid domain") from exc
    if len(normalized) > 253 or "." not in normalized:
        raise ValueError("invalid domain")
    return normalized


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    slug: str = Field(min_length=1, max_length=100)

    _slug = field_validator("slug")(_normalize_slug)


class OrganizationUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    slug: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None

    _slug = field_validator("slug")(_normalize_slug)


class OrganizationResponse(BaseModel):
    id: int
    name: str
    slug: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class OrganizationAccessResponse(OrganizationResponse):
    membership_role: str


class StoreCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    slug: str = Field(min_length=1, max_length=100)
    domain: str | None = Field(default=None, max_length=253)
    company_name: str | None = Field(default=None, max_length=255)
    image_url: str | None = Field(default=None, max_length=1024)
    api_url: str | None = Field(default=None, max_length=1024)
    member_user_ids: list[int] = Field(default_factory=list)
    platform: str = "custom"
    country: str = "SA"
    timezone: str = Field(min_length=1, max_length=64)
    currency: str = Field(min_length=3, max_length=3)

    _slug = field_validator("slug")(_normalize_slug)
    _domain = field_validator("domain")(_normalize_domain)

    @field_validator("platform")
    @classmethod
    def validate_platform(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in _PLATFORMS:
            raise ValueError("unsupported store platform")
        return value

    @field_validator("country")
    @classmethod
    def validate_country(cls, value: str) -> str:
        value = value.strip().upper()
        if country_by_code(value).code == "XX":
            raise ValueError("country must be a supported ISO 3166-1 alpha-2 code")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("timezone must be a valid IANA timezone") from exc
        return value

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str) -> str:
        value = value.strip().upper()
        if not value.isascii() or not value.isalpha():
            raise ValueError("currency must be an ISO 4217 alpha code")
        return value


class StoreUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    slug: str | None = Field(default=None, min_length=1, max_length=100)
    domain: str | None = Field(default=None, max_length=253)
    company_name: str | None = Field(default=None, max_length=255)
    image_url: str | None = Field(default=None, max_length=1024)
    api_url: str | None = Field(default=None, max_length=1024)
    platform: str | None = None
    country: str | None = None
    timezone: str | None = Field(default=None, min_length=1, max_length=64)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    is_active: bool | None = None

    _slug = field_validator("slug")(_normalize_slug)
    _domain = field_validator("domain")(_normalize_domain)

    @field_validator("platform")
    @classmethod
    def validate_platform(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().lower()
        if value not in _PLATFORMS:
            raise ValueError("unsupported store platform")
        return value

    @field_validator("country")
    @classmethod
    def validate_country(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().upper()
        if country_by_code(value).code == "XX":
            raise ValueError("country must be a supported ISO 3166-1 alpha-2 code")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                ZoneInfo(value)
            except ZoneInfoNotFoundError as exc:
                raise ValueError("timezone must be a valid IANA timezone") from exc
        return value

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip().upper()
        if not value.isascii() or not value.isalpha():
            raise ValueError("currency must be an ISO 4217 alpha code")
        return value


class StoreResponse(BaseModel):
    id: int
    organization_id: int
    name: str
    slug: str
    domain: str | None
    company_name: str | None
    image_url: str | None
    api_url: str | None
    platform: str
    country: str
    timezone: str
    currency: str
    is_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class StoreSummaryResponse(StoreResponse):
    connection_status: str = "not_connected"
    data_source: str = "MANUAL_UPLOAD"
    order_count: int = 0
    customer_count: int = 0
    last_import_at: datetime | None = None
    last_import_status: str | None = None


class MembershipCreate(BaseModel):
    user_id: int
    role: str = UserRole.VIEWER.value
    is_active: bool = True

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        if value not in (UserRole.ADMIN.value, UserRole.VIEWER.value):
            raise ValueError("membership role must be admin or viewer")
        return value


class MembershipUpdate(BaseModel):
    role: str | None = None
    is_active: bool | None = None

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str | None) -> str | None:
        if value is not None and value not in (
            UserRole.ADMIN.value,
            UserRole.VIEWER.value,
        ):
            raise ValueError("membership role must be admin or viewer")
        return value


class MembershipResponse(BaseModel):
    id: int
    organization_id: int
    user_id: int
    user_name: str
    user_email: str
    role: str
    is_active: bool
    created_at: datetime
    updated_at: datetime
