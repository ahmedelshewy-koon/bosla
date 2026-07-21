from __future__ import annotations

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.mixins import TimestampMixin


class StatusMapping(Base, TimestampMixin):
    """Configurable original→normalized status mapping (section 15)."""

    __tablename__ = "status_mappings"

    id: Mapped[int] = mapped_column(primary_key=True)
    original_value: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    normalized_status: Mapped[str] = mapped_column(String(32), nullable=False)

    __table_args__ = (
        UniqueConstraint("original_value", name="uq_status_original"),
    )
