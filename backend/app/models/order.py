from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base
from app.models.mixins import SoftDeleteMixin, StoreScopedMixin, TimestampMixin


class Order(Base, TimestampMixin, SoftDeleteMixin, StoreScopedMixin):
    """Order-level record (one per distinct order_number) — section 13."""

    __tablename__ = "orders"

    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(
        ForeignKey("imports.id", ondelete="CASCADE"), index=True, nullable=False
    )
    order_number: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    reference_number: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    customer_key: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    # ISO alpha-2 country of the buyer, derived at import time from the phone
    # prefix of the customer key ("XX" = unknown, NULL = no customer identity).
    country_code: Mapped[str | None] = mapped_column(String(8), index=True, nullable=True)

    created_at_original: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at_parsed: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True, nullable=True
    )
    has_valid_time: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    order_status_original: Mapped[str | None] = mapped_column(String(255), nullable=True)
    order_status_normalized: Mapped[str] = mapped_column(
        String(32), default="UNKNOWN", index=True, nullable=False
    )

    payment_method: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    payment_type: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    payment_brand: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)

    order_total: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    total_source: Mapped[str] = mapped_column(String(16), default="missing", nullable=False)
    total_calculation_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)

    total_cost: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    cost_source: Mapped[str] = mapped_column(String(16), default="missing", nullable=False)

    profit: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    profit_source: Mapped[str] = mapped_column(String(16), default="missing", nullable=False)

    total_qty: Mapped[float | None] = mapped_column(Numeric(18, 4), nullable=True)
    item_count: Mapped[int] = mapped_column(default=0, nullable=False)

    calculation_warning: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source_file: Mapped[str | None] = mapped_column(String(512), nullable=True)
    source_sheet: Mapped[str | None] = mapped_column(String(255), nullable=True)

    import_: Mapped["Import"] = relationship(back_populates="orders")  # noqa: F821
    items: Mapped[list["OrderItem"]] = relationship(  # noqa: F821
        back_populates="order", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        UniqueConstraint("store_id", "order_number", name="uq_orders_store_number"),
        Index("ix_orders_import_status", "import_id", "order_status_normalized"),
        Index("ix_orders_import_date", "import_id", "created_at_parsed"),
        Index("ix_orders_vendor_lookup", "import_id", "customer_key"),
    )
