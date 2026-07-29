from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String
from app.database.types import JSONType
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.mixins import StoreScopedMixin, TimestampMixin


class SourceRow(Base, TimestampMixin, StoreScopedMixin):
    """Raw preserved source row (section 13). Never discards original values."""

    __tablename__ = "source_rows"

    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(
        ForeignKey("imports.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sheet_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    excel_row_number: Mapped[int] = mapped_column(Integer, nullable=False)
    # Full untouched source record, including unknown columns (section 6).
    raw_data: Mapped[dict] = mapped_column(JSONType, nullable=False)
