"""Reusable Integrations foundation: provider catalog + generic status listing.

The catalog here is structural only (provider slug, category, whether the
provider is implemented) — display copy (names, descriptions, icons) is a
frontend/i18n concern, matching how every other enum in this app (order
status, severity, ...) is translated client-side from a stable server key.

GA4's own connect/status/property-selection/test/disconnect logic lives in
``ga4_service`` — that provider carries OAuth-specific fields (encrypted
token, selected property, ...) that don't belong in this generic module.
"""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import encryption
from app.core.exceptions import NotFoundError, ValidationAppError
from app.models.integration import Integration
from app.models.user import User
from app.schemas.integrations import (
    CustomIntegrationCreate,
    CustomIntegrationTestRequest,
    CustomIntegrationTestResult,
    CustomIntegrationUpdate,
    IntegrationRow,
)
from app.services import custom_api_client

# Fixed display order; also the source of truth for which providers exist.
PROVIDER_CATALOG: dict[str, dict[str, object]] = {
    "ga4": {"category": "analytics", "implemented": True, "display_name": "Google Analytics 4"},
    "google_search_console": {
        "category": "analytics", "implemented": False, "display_name": "Google Search Console",
    },
    "whatsapp": {
        "category": "messaging", "implemented": False, "display_name": "WhatsApp Business Cloud API",
    },
    "shopify": {"category": "ecommerce", "implemented": False, "display_name": "Shopify"},
    "woocommerce": {"category": "ecommerce", "implemented": False, "display_name": "WooCommerce"},
    "salla": {"category": "ecommerce", "implemented": False, "display_name": "Salla"},
    "zid": {"category": "ecommerce", "implemented": False, "display_name": "Zid"},
    "stripe": {"category": "payments", "implemented": False, "display_name": "Stripe"},
    "slack": {"category": "messaging", "implemented": False, "display_name": "Slack"},
    "google_sheets": {
        "category": "productivity", "implemented": False, "display_name": "Google Sheets",
    },
    "meta_ads": {"category": "marketing", "implemented": False, "display_name": "Meta Ads"},
    "tiktok_ads": {"category": "marketing", "implemented": False, "display_name": "TikTok Ads"},
    "webhook": {"category": "developer", "implemented": False, "display_name": "Webhook / REST API"},
}

CUSTOM_PROVIDER_PREFIX = "custom_"


def _ensure_known_provider(provider: str) -> dict[str, object]:
    meta = PROVIDER_CATALOG.get(provider)
    if meta is None:
        raise NotFoundError("التكامل المطلوب غير معروف.", "Unknown integration provider.")
    return meta


def _serialize(provider: str, row: Integration | None) -> IntegrationRow:
    meta = PROVIDER_CATALOG[provider]
    implemented = bool(meta["implemented"])
    if row is None:
        status = "coming_soon" if not implemented else "not_connected"
        return IntegrationRow(
            provider=provider,
            display_name=str(meta["display_name"]),
            category=str(meta["category"]),
            implemented=implemented,
            status=status,
            enabled=False,
            account_identifier=None,
            last_tested_at=None,
            last_success_at=None,
            last_error=None,
            updated_at=None,
        )
    # GA4's generic list row shows the connected Google account as its
    # identifier — the richer fields (property id, site domain, ...) are only
    # available via GET /integrations/ga4/status.
    account_identifier = row.google_account_email if provider == "ga4" else row.account_identifier
    return IntegrationRow(
        provider=provider,
        display_name=row.display_name,
        category=str(meta["category"]),
        implemented=implemented,
        status=row.status,
        enabled=row.enabled,
        account_identifier=account_identifier,
        last_tested_at=row.last_tested_at,
        last_success_at=row.last_success_at,
        last_error=row.last_error,
        updated_at=row.updated_at,
    )


def _is_custom(row: Integration) -> bool:
    return row.provider.startswith(CUSTOM_PROVIDER_PREFIX) and bool(
        row.public_settings.get("custom")
    )


def _serialize_custom(row: Integration) -> IntegrationRow:
    settings = row.public_settings
    return IntegrationRow(
        provider=row.provider,
        display_name=row.display_name,
        category=str(settings.get("category") or "developer"),
        implemented=True,
        custom=True,
        status=row.status,
        enabled=row.enabled,
        description=settings.get("description"),
        base_url=settings.get("base_url"),
        auth_type=settings.get("auth_type") or "none",
        auth_header=settings.get("auth_header"),
        method=settings.get("method") or "GET",
        endpoint_path=settings.get("endpoint_path") or "",
        query_params=settings.get("query_params") or {},
        headers=settings.get("headers") or {},
        body=settings.get("body"),
        has_secret=bool(row.encrypted_secret),
        preset=settings.get("preset"),
        account_identifier=row.account_identifier,
        last_tested_at=row.last_tested_at,
        last_success_at=row.last_success_at,
        last_error=row.last_error,
        updated_at=row.updated_at,
    )


def _get_row(db: Session, provider: str) -> Integration | None:
    return db.execute(select(Integration).where(Integration.provider == provider)).scalar_one_or_none()


def list_integrations(db: Session) -> list[IntegrationRow]:
    rows = {r.provider: r for r in db.execute(select(Integration)).scalars().all()}
    catalog = [_serialize(provider, rows.get(provider)) for provider in PROVIDER_CATALOG]
    custom = sorted(
        (_serialize_custom(row) for row in rows.values() if _is_custom(row)),
        key=lambda row: row.display_name.casefold(),
    )
    return [*catalog, *custom]


def get_integration(db: Session, provider: str) -> IntegrationRow:
    if provider in PROVIDER_CATALOG:
        return _serialize(provider, _get_row(db, provider))
    row = _get_row(db, provider)
    if row is None or not _is_custom(row):
        raise NotFoundError("التكامل المطلوب غير معروف.", "Unknown integration provider.")
    return _serialize_custom(row)


def _custom_settings(body: CustomIntegrationCreate) -> dict:
    if body.auth_type == "none":
        auth_header = None
    else:
        auth_header = body.auth_header or (
            "Authorization" if body.auth_type == "bearer" else "X-API-Key"
        )
    return {
        "custom": True,
        "description": body.description,
        "base_url": str(body.base_url).rstrip("/"),
        "category": body.category,
        "auth_type": body.auth_type,
        "auth_header": auth_header,
        "preset": body.preset,
        "method": body.method,
        "endpoint_path": body.endpoint_path,
        "query_params": body.query_params,
        "headers": body.headers,
        "body": body.body,
    }


def create_custom_integration(
    db: Session,
    body: CustomIntegrationCreate,
    admin: User,
) -> IntegrationRow:
    if body.auth_type != "none" and not body.secret:
        raise ValidationAppError(
            "أدخل مفتاح الاتصال أو رمز الوصول.",
            "Enter an API key or access token.",
        )
    provider = f"{CUSTOM_PROVIDER_PREFIX}{uuid4().hex[:20]}"
    row = Integration(
        provider=provider,
        status="connected",
        display_name=body.display_name.strip(),
        public_settings=_custom_settings(body),
        account_identifier=str(body.base_url).rstrip("/"),
        enabled=True,
        encrypted_secret=encryption.encrypt(body.secret) if body.secret else None,
        created_by=admin.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _serialize_custom(row)


def _get_custom_row(db: Session, provider: str) -> Integration:
    row = _get_row(db, provider)
    if row is None or not _is_custom(row):
        raise NotFoundError("التكامل المخصص غير موجود.", "Custom integration not found.")
    return row


def update_custom_integration(
    db: Session,
    provider: str,
    body: CustomIntegrationUpdate,
) -> IntegrationRow:
    row = _get_custom_row(db, provider)
    changes = body.model_dump(exclude_unset=True)
    public = dict(row.public_settings)
    auth_type_changed = "auth_type" in changes
    auth_header_changed = "auth_header" in changes

    if "display_name" in changes:
        row.display_name = changes.pop("display_name").strip()
    if "base_url" in changes:
        base_url = str(changes.pop("base_url")).rstrip("/")
        public["base_url"] = base_url
        row.account_identifier = base_url
    if "secret" in changes:
        row.encrypted_secret = encryption.encrypt(changes.pop("secret"))
    for key in (
        "description",
        "category",
        "auth_type",
        "auth_header",
        "method",
        "endpoint_path",
        "query_params",
        "headers",
        "body",
    ):
        if key in changes:
            public[key] = changes.pop(key)

    auth_type = public.get("auth_type") or "none"
    if auth_type == "none":
        row.encrypted_secret = None
        public["auth_header"] = None
    elif not row.encrypted_secret:
        raise ValidationAppError(
            "أدخل مفتاح الاتصال أو رمز الوصول.",
            "Enter an API key or access token.",
        )
    if auth_type != "none" and (auth_type_changed and not auth_header_changed):
        public["auth_header"] = (
            "Authorization" if auth_type == "bearer" else "X-API-Key"
        )
    elif auth_type != "none" and not public.get("auth_header"):
        public["auth_header"] = "Authorization" if auth_type == "bearer" else "X-API-Key"

    row.public_settings = public
    row.status = "connected"
    row.enabled = True
    db.commit()
    db.refresh(row)
    return _serialize_custom(row)


def delete_custom_integration(db: Session, provider: str) -> None:
    row = _get_custom_row(db, provider)
    db.delete(row)
    db.commit()


def test_custom_configuration(
    db: Session,
    body: CustomIntegrationTestRequest,
) -> CustomIntegrationTestResult:
    stored_row = _get_custom_row(db, body.provider) if body.provider else None
    secret = body.secret
    if not secret and stored_row and stored_row.encrypted_secret:
        secret = encryption.decrypt(stored_row.encrypted_secret)

    if body.auth_type != "none" and not secret:
        return CustomIntegrationTestResult(
            ok=False,
            duration_ms=0,
            error="Enter an API key or access token before testing.",
        )

    result = custom_api_client.execute_test_request(
        base_url=str(body.base_url).rstrip("/"),
        method=body.method,
        endpoint_path=body.endpoint_path,
        query_params=body.query_params,
        headers=body.headers,
        body=body.body,
        auth_type=body.auth_type,
        auth_header=body.auth_header,
        secret=secret,
    )

    if stored_row:
        now = datetime.now(UTC)
        stored_row.last_tested_at = now
        stored_row.last_error = result.error if not result.ok else None
        if result.ok:
            stored_row.last_success_at = now
            stored_row.status = "connected"
        db.commit()
    return result
