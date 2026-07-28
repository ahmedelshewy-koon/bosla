"""Shift analytics (analytics 'Employees' tab) — time-of-day window + brand
totals, independent of any per-order employee attribution (see
0010_remove_employee_shift_analytics for why that was abandoned).
"""

from __future__ import annotations

from datetime import date, datetime, time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database.session import Base
from app.models.customer import Customer
from app.models.imports import Import
from app.models.order import Order
from app.models.order_item import OrderItem
from app.schemas.shift import ShiftFilter
from app.services import shift_service as svc

_SEQ = iter(range(1, 100000))


@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _import(db) -> Import:
    imp = Import(
        original_filename="t.xlsx", stored_filename="x", file_hash="H",
        file_size=1, file_type="xlsx", status="COMPLETED",
    )
    db.add(imp)
    db.flush()
    return imp


def _order(db, imp, dt, *, has_valid_time=True, status="COMPLETED", customer_key=None):
    o = Order(
        import_id=imp.id,
        order_number=f"O{next(_SEQ)}",
        created_at_parsed=dt,
        has_valid_time=has_valid_time,
        order_status_normalized=status,
        order_total=100.0,
        total_source="original",
        customer_key=customer_key,
    )
    db.add(o)
    db.flush()
    return o


def _item(db, order, imp, brand, *, coins=10.0):
    db.add(OrderItem(order_id=order.id, import_id=imp.id, brand_name=brand, coins_num=coins))
    db.flush()


def _customer(db, imp, key, user_name):
    db.add(Customer(import_id=imp.id, customer_key=key, user_name=user_name))
    db.flush()


def _f(date_from, date_to, tf, tt, import_id=None, brand_name=None, user_name=None):
    return ShiftFilter(
        date_from=date.fromisoformat(date_from), date_to=date.fromisoformat(date_to),
        time_from=time.fromisoformat(tf), time_to=time.fromisoformat(tt),
        import_id=import_id, brand_name=brand_name, user_name=user_name,
    )


def test_brand_totals_and_orders_in_window(db):
    imp = _import(db)
    # Inside the 14:00-22:00 window.
    o1 = _order(db, imp, datetime(2026, 7, 10, 15, 0))
    _item(db, o1, imp, "PUBG", coins=20.0)
    o2 = _order(db, imp, datetime(2026, 7, 10, 21, 59))
    _item(db, o2, imp, "PUBG", coins=5.0)
    _item(db, o2, imp, "FreeFire", coins=8.0)
    # Outside the window (morning).
    o3 = _order(db, imp, datetime(2026, 7, 10, 9, 0))
    _item(db, o3, imp, "PUBG", coins=100.0)

    f = _f("2026-07-10", "2026-07-10", "14:00", "22:00")
    brands = svc.brand_breakdown(db, f)
    pubg = next(b for b in brands if b["brand_name"] == "PUBG")
    assert pubg["total_orders"] == 2
    assert pubg["total_coins"] == 25.0
    ff = next(b for b in brands if b["brand_name"] == "FreeFire")
    assert ff["total_orders"] == 1
    assert ff["total_coins"] == 8.0

    listed = svc.listing(db, f)
    assert listed["total"] == 2
    assert {o["order_number"] for o in listed["items"]} == {o1.order_number, o2.order_number}


def test_overnight_window_wraps_midnight(db):
    imp = _import(db)
    inside_late = _order(db, imp, datetime(2026, 7, 10, 23, 30))
    _item(db, inside_late, imp, "A", coins=1.0)
    inside_early = _order(db, imp, datetime(2026, 7, 11, 1, 0))
    _item(db, inside_early, imp, "A", coins=2.0)
    outside = _order(db, imp, datetime(2026, 7, 11, 12, 0))
    _item(db, outside, imp, "A", coins=4.0)

    # 22:00 -> 02:00, spanning two calendar days.
    f = _f("2026-07-10", "2026-07-11", "22:00", "02:00")
    brands = svc.brand_breakdown(db, f)
    a = next(b for b in brands if b["brand_name"] == "A")
    assert a["total_orders"] == 2
    assert a["total_coins"] == 3.0


def test_date_only_rows_excluded_from_time_window(db):
    """A row with no real time-of-day defaults to midnight at parse time — it
    must never silently match a window just because 00:00 falls inside it."""
    imp = _import(db)
    date_only = _order(db, imp, datetime(2026, 7, 10, 0, 0), has_valid_time=False)
    _item(db, date_only, imp, "A", coins=99.0)
    real_midnight = _order(db, imp, datetime(2026, 7, 10, 0, 0), has_valid_time=True)
    _item(db, real_midnight, imp, "A", coins=1.0)

    f = _f("2026-07-10", "2026-07-10", "00:00", "01:00")
    brands = svc.brand_breakdown(db, f)
    a = next(b for b in brands if b["brand_name"] == "A")
    assert a["total_orders"] == 1
    assert a["total_coins"] == 1.0


def test_date_range_spans_multiple_days_same_time_window(db):
    imp = _import(db)
    for day in (10, 11, 12):
        o = _order(db, imp, datetime(2026, 7, day, 15, 0))
        _item(db, o, imp, "A", coins=1.0)
        # Outside the daily window on the same day.
        o_out = _order(db, imp, datetime(2026, 7, day, 8, 0))
        _item(db, o_out, imp, "A", coins=50.0)

    f = _f("2026-07-10", "2026-07-12", "14:00", "22:00")
    brands = svc.brand_breakdown(db, f)
    a = next(b for b in brands if b["brand_name"] == "A")
    assert a["total_orders"] == 3
    assert a["total_coins"] == 3.0


def test_soft_deleted_orders_and_imports_excluded(db):
    imp = _import(db)
    o = _order(db, imp, datetime(2026, 7, 10, 15, 0))
    _item(db, o, imp, "A", coins=1.0)
    o.deleted_at = datetime(2026, 7, 11)
    db.flush()

    f = _f("2026-07-10", "2026-07-10", "14:00", "22:00")
    assert svc.brand_breakdown(db, f) == []
    assert svc.listing(db, f)["total"] == 0


def test_full_day_window_includes_date_only_rows(db):
    """A full 00:00-23:59 window has no meaningful shift to misattribute, so
    date-only rows (no real time-of-day) should not be excluded from it —
    otherwise a per-employee/per-day report would silently drop them."""
    imp = _import(db)
    date_only = _order(db, imp, datetime(2026, 7, 10, 0, 0), has_valid_time=False)
    _item(db, date_only, imp, "A", coins=99.0)
    timed = _order(db, imp, datetime(2026, 7, 10, 15, 0), has_valid_time=True)
    _item(db, timed, imp, "A", coins=1.0)

    f = _f("2026-07-10", "2026-07-10", "00:00", "23:59")
    brands = svc.brand_breakdown(db, f)
    a = next(b for b in brands if b["brand_name"] == "A")
    assert a["total_orders"] == 2
    assert a["total_coins"] == 100.0


def test_employee_filter_matches_orders_by_user_name(db):
    """user_name (the sheet's buyer/account column) doubles as the real
    employee identity filter — orders join to it via Customer.customer_key."""
    imp = _import(db)
    _customer(db, imp, "cust:ahmed", "ahmed")
    _customer(db, imp, "cust:sara", "sara")
    o1 = _order(db, imp, datetime(2026, 7, 10, 15, 0), customer_key="cust:ahmed")
    _item(db, o1, imp, "PUBG", coins=10.0)
    o2 = _order(db, imp, datetime(2026, 7, 10, 16, 0), customer_key="cust:sara")
    _item(db, o2, imp, "PUBG", coins=20.0)

    f = _f("2026-07-10", "2026-07-10", "00:00", "23:59", user_name="ahmed")
    listed = svc.listing(db, f)
    assert listed["total"] == 1
    assert listed["items"][0]["order_number"] == o1.order_number


def test_employee_options_lists_distinct_user_names_with_orders(db):
    imp = _import(db)
    _customer(db, imp, "cust:ahmed", "ahmed")
    _customer(db, imp, "cust:sara", "sara")
    # No order ever placed under this customer — must not show up as an option.
    _customer(db, imp, "cust:idle", "idle")
    _order(db, imp, datetime(2026, 7, 10, 15, 0), customer_key="cust:ahmed")
    _order(db, imp, datetime(2026, 7, 10, 16, 0), customer_key="cust:sara")

    assert svc.employee_options(db) == ["ahmed", "sara"]


def test_daily_breakdown_groups_orders_by_calendar_day(db):
    imp = _import(db)
    o1 = _order(db, imp, datetime(2026, 7, 10, 15, 0))
    _item(db, o1, imp, "A", coins=10.0)
    o2 = _order(db, imp, datetime(2026, 7, 10, 20, 0))
    _item(db, o2, imp, "A", coins=5.0)
    o3 = _order(db, imp, datetime(2026, 7, 11, 9, 0))
    _item(db, o3, imp, "A", coins=7.0)

    f = _f("2026-07-10", "2026-07-11", "00:00", "23:59")
    daily = svc.daily_breakdown(db, f)
    assert [d["day"] for d in daily] == ["2026-07-10", "2026-07-11"]
    day1 = daily[0]
    assert day1["total_orders"] == 2
    assert day1["total_coins"] == 15.0
    assert daily[1]["total_orders"] == 1
    assert daily[1]["total_coins"] == 7.0
