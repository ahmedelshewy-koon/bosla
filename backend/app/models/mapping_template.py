from __future__ import annotations

from sqlalchemy import ForeignKey, String, UniqueConstraint
from app.database.types import JSONType
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.mixins import StoreScopedMixin, TimestampMixin


class MappingTemplate(Base, TimestampMixin, StoreScopedMixin):
    """Reusable column-mapping template for files with the same structure (section 10)."""

    __tablename__ = "mapping_templates"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    column_mapping: Mapped[dict] = mapped_column(JSONType, nullable=False)
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    __table_args__ = (
        UniqueConstraint("store_id", "name", name="uq_mapping_templates_store_name"),
    )
