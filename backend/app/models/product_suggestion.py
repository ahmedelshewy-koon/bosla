from __future__ import annotations

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.mixins import StoreScopedMixin, TimestampMixin


class ProductSuggestionAction(Base, TimestampMixin, StoreScopedMixin):
    """A user's decision (applied/dismissed) on a system-generated promotion
    suggestion for a product (section 32). Absence of a row means "pending"."""

    __tablename__ = "product_suggestion_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    product_name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)  # "applied" | "dismissed"
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    acted_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )

    __table_args__ = (
        UniqueConstraint(
            "store_id", "product_name", name="uq_product_suggestion_store_product"
        ),
    )
