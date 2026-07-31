from __future__ import annotations

from sqlalchemy import ForeignKey, Index, Numeric, String
from app.database.types import JSONType
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.mixins import StoreScopedMixin, TimestampMixin


class OrderItem(Base, TimestampMixin, StoreScopedMixin):
    """Order-item record — one per source product row within an order (section 13)."""

    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    order_id: Mapped[int] = mapped_column(
        ForeignKey("orders.id", ondelete="CASCADE"), index=True, nullable=False
    )
    source_row_id: Mapped[int | None] = mapped_column(
        ForeignKey("source_rows.id", ondelete="SET NULL"), nullable=True
    )
    import_id: Mapped[int] = mapped_column(
        ForeignKey("imports.id", ondelete="CASCADE"), index=True, nullable=False
    )

    product_id: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    product_name: Mapped[str | None] = mapped_column(String(512), index=True, nullable=True)
    brand_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    vendor_name: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)

    coins_num: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    unit_price: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    cost_price: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    qty: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    line_total: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    cost_sold: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    profit: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)

    raw_data: Mapped[dict | None] = mapped_column(JSONType, nullable=True)

    order: Mapped["Order"] = relationship(back_populates="items")  # noqa: F821

    __table_args__ = (
        Index("ix_items_import_product", "import_id", "product_name"),
        Index("ix_items_import_vendor", "import_id", "vendor_name"),
    )
