from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String
from app.database.types import JSONType
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.constants import ImportStatus
from app.database.session import Base
from app.models.mixins import SoftDeleteMixin, StoreScopedMixin, TimestampMixin


class Import(Base, TimestampMixin, SoftDeleteMixin, StoreScopedMixin):
    """One uploaded file → one import run (section 32)."""

    __tablename__ = "imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    file_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    file_type: Mapped[str] = mapped_column(String(16), nullable=False)
    source_type: Mapped[str] = mapped_column(
        String(32), default="MANUAL_UPLOAD", nullable=False, index=True
    )

    sheet_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    header_row: Mapped[int | None] = mapped_column(Integer, nullable=True)

    mapping_json: Mapped[dict | None] = mapped_column(JSONType, nullable=True)
    settings_json: Mapped[dict | None] = mapped_column(JSONType, nullable=True)

    row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    valid_row_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    issue_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    date_from: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    date_to: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    order_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_sales: Mapped[float] = mapped_column(default=0.0, nullable=False)

    status: Mapped[str] = mapped_column(
        String(32), default=ImportStatus.UPLOADED.value, nullable=False, index=True
    )
    duplicate_action: Mapped[str | None] = mapped_column(String(32), nullable=True)
    duplicate_of_id: Mapped[int | None] = mapped_column(
        ForeignKey("imports.id", ondelete="SET NULL"), nullable=True
    )
    error_message: Mapped[str | None] = mapped_column(String(1024), nullable=True)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    progress_stage: Mapped[str | None] = mapped_column(String(64), nullable=True)

    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    orders: Mapped[list["Order"]] = relationship(  # noqa: F821
        back_populates="import_", cascade="all, delete-orphan", passive_deletes=True
    )
