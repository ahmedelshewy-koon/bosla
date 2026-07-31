from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.database.types import JSONType
from app.models.mixins import StoreScopedMixin, TimestampMixin


class Job(Base, TimestampMixin, StoreScopedMixin):
    """Persisted background job state (Track E).

    The database row — not the queue — is the source of truth for job state,
    so jobs survive API/worker restarts and can be reconciled on startup.
    """

    __tablename__ = "jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(36), unique=True, index=True, nullable=False)
    type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True, nullable=True
    )
    import_id: Mapped[int | None] = mapped_column(
        ForeignKey("imports.id", ondelete="CASCADE"), index=True, nullable=True
    )
    params_json: Mapped[dict | None] = mapped_column(JSONType, nullable=True)

    status: Mapped[str] = mapped_column(String(16), index=True, nullable=False, default="queued")
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    progress_stage: Mapped[str | None] = mapped_column(String(128), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    error_code: Mapped[str | None] = mapped_column(String(48), nullable=True)
    error_ar: Mapped[str | None] = mapped_column(String(512), nullable=True)
    error_en: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Output artifact (exports): stored under the exports dir, never a
    # client-supplied path.
    output_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    output_media_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    output_size: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        Index("ix_jobs_user_status", "user_id", "status"),
        Index("ix_jobs_type_import", "type", "import_id", "status"),
    )
