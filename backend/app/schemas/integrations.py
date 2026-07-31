"""Request/response schemas for the Integrations foundation (Phase 1)."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any, Literal

from pydantic import AnyHttpUrl, BaseModel, Field, field_validator


class IntegrationRow(BaseModel):
    """Safe, public projection of an integration's status — never secrets."""

    provider: str
    display_name: str
    category: str
    implemented: bool
    custom: bool = False
    status: str
    enabled: bool
    description: str | None = None
    base_url: str | None = None
    auth_type: str | None = None
    auth_header: str | None = None
    method: str = "GET"
    endpoint_path: str = ""
    query_params: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    body: Any | None = None
    has_secret: bool = False
    preset: str | None = None
    account_identifier: str | None
    last_tested_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    updated_at: datetime | None


IntegrationCategory = Literal[
    "analytics",
    "ecommerce",
    "marketing",
    "messaging",
    "payments",
    "productivity",
    "developer",
]
IntegrationAuthType = Literal["none", "bearer", "api_key"]
IntegrationHttpMethod = Literal["GET", "POST", "PUT", "PATCH", "DELETE"]

_FORBIDDEN_HEADERS = {
    "authorization",
    "connection",
    "content-length",
    "cookie",
    "host",
    "proxy-authorization",
    "set-cookie",
    "transfer-encoding",
    "x-forwarded-for",
    "x-real-ip",
}


def _validate_header_name(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value or not all(ch.isalnum() or ch == "-" for ch in value):
        raise ValueError("Invalid HTTP header name")
    return value


def _validate_pairs(value: dict[str, str], *, headers: bool = False) -> dict[str, str]:
    if len(value) > 30:
        raise ValueError("A maximum of 30 entries is allowed")
    cleaned: dict[str, str] = {}
    for raw_key, raw_value in value.items():
        key = raw_key.strip()
        item_value = raw_value.strip()
        if not key or len(key) > 100 or len(item_value) > 2000:
            raise ValueError("Invalid key/value entry")
        if "\r" in item_value or "\n" in item_value:
            raise ValueError("Header and parameter values cannot contain new lines")
        if headers:
            _validate_header_name(key)
            if key.casefold() in _FORBIDDEN_HEADERS:
                raise ValueError(f"Header '{key}' is managed by the server")
        cleaned[key] = item_value
    return cleaned


def _validate_endpoint_path(value: str) -> str:
    value = value.strip()
    if "://" in value or value.startswith("//"):
        raise ValueError("Endpoint path must be relative to the base URL")
    return value


def _validate_body_size(value: Any | None) -> Any | None:
    if value is not None and len(json.dumps(value, ensure_ascii=False).encode("utf-8")) > 50_000:
        raise ValueError("JSON body must not exceed 50 KB")
    return value


class CustomIntegrationCreate(BaseModel):
    display_name: str = Field(min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    base_url: AnyHttpUrl
    category: IntegrationCategory = "developer"
    auth_type: IntegrationAuthType = "none"
    auth_header: str | None = Field(default=None, max_length=100)
    secret: str | None = Field(default=None, min_length=1, max_length=4096)
    preset: str | None = Field(default=None, max_length=64)
    method: IntegrationHttpMethod = "GET"
    endpoint_path: str = Field(default="", max_length=500)
    query_params: dict[str, str] = Field(default_factory=dict)
    headers: dict[str, str] = Field(default_factory=dict)
    body: Any | None = None

    @field_validator("auth_header")
    @classmethod
    def valid_header_name(cls, value: str | None) -> str | None:
        return _validate_header_name(value)

    @field_validator("endpoint_path")
    @classmethod
    def valid_endpoint_path(cls, value: str) -> str:
        return _validate_endpoint_path(value)

    @field_validator("query_params")
    @classmethod
    def valid_query_params(cls, value: dict[str, str]) -> dict[str, str]:
        return _validate_pairs(value)

    @field_validator("headers")
    @classmethod
    def valid_headers(cls, value: dict[str, str]) -> dict[str, str]:
        return _validate_pairs(value, headers=True)

    @field_validator("body")
    @classmethod
    def valid_body(cls, value: Any | None) -> Any | None:
        return _validate_body_size(value)


class CustomIntegrationUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    base_url: AnyHttpUrl | None = None
    category: IntegrationCategory | None = None
    auth_type: IntegrationAuthType | None = None
    auth_header: str | None = Field(default=None, max_length=100)
    secret: str | None = Field(default=None, min_length=1, max_length=4096)
    method: IntegrationHttpMethod | None = None
    endpoint_path: str | None = Field(default=None, max_length=500)
    query_params: dict[str, str] | None = None
    headers: dict[str, str] | None = None
    body: Any | None = None

    @field_validator("auth_header")
    @classmethod
    def valid_header_name(cls, value: str | None) -> str | None:
        return _validate_header_name(value)

    @field_validator("endpoint_path")
    @classmethod
    def valid_endpoint_path(cls, value: str | None) -> str | None:
        return _validate_endpoint_path(value) if value is not None else None

    @field_validator("query_params")
    @classmethod
    def valid_query_params(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        return _validate_pairs(value) if value is not None else None

    @field_validator("headers")
    @classmethod
    def valid_headers(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        return _validate_pairs(value, headers=True) if value is not None else None

    @field_validator("body")
    @classmethod
    def valid_body(cls, value: Any | None) -> Any | None:
        return _validate_body_size(value)


class CustomIntegrationTestRequest(CustomIntegrationCreate):
    provider: str | None = Field(default=None, max_length=64)
    display_name: str = Field(default="API test", min_length=2, max_length=100)


class CustomIntegrationTestResult(BaseModel):
    ok: bool
    status_code: int | None = None
    duration_ms: int
    content_type: str | None = None
    body_preview: Any | None = None
    truncated: bool = False
    error: str | None = None
