from __future__ import annotations

from sqlalchemy import String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base
from app.models.mixins import StoreScopedMixin, TimestampMixin


class Employee(Base, TimestampMixin, StoreScopedMixin):
    """Named staff member, selectable as a label on the shift-window report
    (analytics 'Employees' tab).

    Orders are never attributed to an employee — no reliable shift/attendance
    signal exists (see ``0010_remove_employee_shift_analytics``). This table
    only lets a manager tag which staff member a manually-picked date/time
    window belongs to.
    """

    __tablename__ = "employees"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255), index=True, nullable=False)

    __table_args__ = (
        UniqueConstraint("store_id", "name", name="uq_employees_store_name"),
    )
