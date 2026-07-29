from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.mixins import StoreScopedMixin, TimestampMixin


class Customer(Base, TimestampMixin, StoreScopedMixin):
    """Deduplicated customer identity (section 12)."""

    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(
        ForeignKey("imports.id", ondelete="CASCADE"), index=True, nullable=False
    )
    customer_key: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    customer_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    display_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    user_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    customer_name: Mapped[str | None] = mapped_column(String(512), nullable=True)
    mobile_original: Mapped[str | None] = mapped_column(String(64), nullable=True)
    mobile_normalized: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)

    first_purchase_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_purchase_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("store_id", "customer_key", name="uq_customer_store_key"),
        Index("ix_customers_store_key", "store_id", "customer_key"),
    )
