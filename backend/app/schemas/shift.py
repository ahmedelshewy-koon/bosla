"""Filter for the shift/time-window brand breakdown (analytics 'Employees' tab).

Separate from ``AnalyticsFilter`` because it adds a daily time-of-day range on
top of the calendar date range — a shape none of the other dashboard endpoints
need. All four fields are required: without them the "orders during this
shift" query has no meaningful default.
"""

from __future__ import annotations

from datetime import date, time

from fastapi import Query
from pydantic import BaseModel


class ShiftFilter(BaseModel):
    date_from: date
    date_to: date
    time_from: time
    time_to: time
    import_id: int | None = None
    brand_name: str | None = None
    # The sheet's "user_name" column — normally a buyer/account-identity
    # fallback (see app.models.customer), but for Bosla's sheets it also
    # records which staff account processed the order, so it doubles as the
    # real "Employee" identity filter here.
    user_name: str | None = None


def shift_filter_params(
    date_from: date = Query(..., description="أول يوم في المدى"),
    date_to: date = Query(..., description="آخر يوم في المدى"),
    time_from: time = Query(..., description="بداية نطاق الوقت (يوميًا)"),
    time_to: time = Query(..., description="نهاية نطاق الوقت (يوميًا)"),
    import_id: int | None = Query(None),
    brand_name: str | None = Query(None),
    user_name: str | None = Query(None, description="الموظف (عمود user_name في الشيت)"),
) -> ShiftFilter:
    return ShiftFilter(
        date_from=date_from, date_to=date_to,
        time_from=time_from, time_to=time_to,
        import_id=import_id, brand_name=brand_name, user_name=user_name,
    )
