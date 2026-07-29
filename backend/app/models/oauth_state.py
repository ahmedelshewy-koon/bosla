from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.mixins import StoreScopedMixin


class OAuthState(Base, StoreScopedMixin):
    """Single-use, HMAC-hashed CSRF state for OAuth authorization-code flows.

    Mirrors ``RefreshSession``'s hash-stored / replay-guarded shape (see
    ``auth_service.py``): the raw state value is never stored, only its hash,
    and ``consumed_at`` makes replay of a captured state impossible.
    """

    __tablename__ = "oauth_states"
    __table_args__ = (
        Index(
            "ix_oauth_states_store_provider_expiry",
            "store_id",
            "provider",
            "expires_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(64), nullable=False)
    state_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    redirect_uri_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
