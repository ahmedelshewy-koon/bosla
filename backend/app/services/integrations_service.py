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

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.integration import Integration
from app.schemas.integrations import IntegrationRow

# Fixed display order; also the source of truth for which providers exist.
PROVIDER_CATALOG: dict[str, dict[str, object]] = {
    "ga4": {"category": "analytics", "implemented": True, "display_name": "Google Analytics 4"},
    "google_search_console": {
        "category": "analytics", "implemented": False, "display_name": "Google Search Console",
    },
    "whatsapp": {
        "category": "messaging", "implemented": False, "display_name": "WhatsApp Business Cloud API",
    },
}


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


def _get_row(db: Session, provider: str) -> Integration | None:
    return db.execute(select(Integration).where(Integration.provider == provider)).scalar_one_or_none()


def list_integrations(db: Session) -> list[IntegrationRow]:
    rows = {r.provider: r for r in db.execute(select(Integration)).scalars().all()}
    return [_serialize(provider, rows.get(provider)) for provider in PROVIDER_CATALOG]


def get_integration(db: Session, provider: str) -> IntegrationRow:
    _ensure_known_provider(provider)
    return _serialize(provider, _get_row(db, provider))
