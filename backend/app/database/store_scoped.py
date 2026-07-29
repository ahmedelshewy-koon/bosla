from __future__ import annotations

from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column


class StoreScopedMixin:
    """Marks rows that belong to exactly one Store."""

    store_id: Mapped[int] = mapped_column(
        ForeignKey("stores.id", ondelete="RESTRICT"),
        default=1,
        nullable=False,
        index=True,
    )
