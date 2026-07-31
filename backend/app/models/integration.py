from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import JSONType
from app.models.mixins import StoreScopedMixin, TimestampMixin


class Integration(Base, TimestampMixin, StoreScopedMixin):
    """Third-party integration configuration & status (Integrations Phase 1).

    ``public_settings`` holds non-secret configuration only. Encrypted OAuth
    credentials (GA4) live in their own column below — ``encrypted_refresh_token``
    is a Fernet ciphertext (see ``app.core.encryption``), never a raw secret,
    and is deliberately excluded from every response schema (``GA4StatusOut``,
    ``IntegrationRow``) so a leak surface never grows by accident.
    """

    __tablename__ = "integrations"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="not_connected", nullable=False)
    display_name: Mapped[str] = mapped_column(String(255), nullable=False)
    public_settings: Mapped[dict] = mapped_column(JSONType, default=dict, nullable=False)
    account_identifier: Mapped[str | None] = mapped_column(String(255), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    # --- GA4 OAuth reporting integration (encrypted credential + selected property) ---
    encrypted_refresh_token: Mapped[str | None] = mapped_column(Text, nullable=True)
    google_subject_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    google_account_email: Mapped[str | None] = mapped_column(String(255), nullable=True)
    ga4_account_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ga4_property_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    ga4_property_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    site_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    encrypted_secret: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("store_id", "provider", name="uq_integrations_store_provider"),
    )
