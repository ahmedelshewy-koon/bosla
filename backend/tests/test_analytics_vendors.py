"""Vendor analytics — correctness + N+1 query-count regression guard.

The vendor breakdown used to issue ``1 + 2N`` queries (a per-vendor customers
count and completion query). It is now a single grouped statement. These tests
lock in both the aggregated values and the constant query count so the N+1
cannot silently return.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database.session import Base
from app.models.imports import Import
from app.models.order import Order
from app.models.order_item import OrderItem
from app.schemas.filters import AnalyticsFilter
from app.services import analytics_service as svc

ALL = AnalyticsFilter(sales_status_scope="all")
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


def _order(db, imp, customer, *, status="COMPLETED", dt=None):
    o = Order(
        import_id=imp.id,
        order_number=f"O{next(_SEQ)}",
        customer_key=customer,
        created_at_parsed=dt or datetime(2026, 6, 5),
        has_valid_time=True,
        order_status_normalized=status,
        order_total=100.0,
        total_source="original",
    )
    db.add(o)
    db.flush()
    return o


def _item(db, order, imp, vendor, product, *, line_total=50.0, qty=1.0,
          cost_sold=30.0, profit=20.0):
    db.add(OrderItem(
        order_id=order.id, import_id=imp.id, vendor_name=vendor,
        product_name=product, line_total=line_total, qty=qty,
        cost_sold=cost_sold, profit=profit,
    ))
    db.flush()


def _by_name(rows, name):
    return next(r for r in rows if r["vendor_name"] == name)


def _seed(db):
    """Two vendors, mixed customers and completion states."""
    imp = _import(db)
    # Vendor A: 3 orders, 2 distinct customers, 2 completed / 1 cancelled.
    o1 = _order(db, imp, "C1", status="COMPLETED")
    _item(db, o1, imp, "A", "P1")
    o2 = _order(db, imp, "C1", status="COMPLETED")
    _item(db, o2, imp, "A", "P2")
    o3 = _order(db, imp, "C2", status="CANCELLED")
    _item(db, o3, imp, "A", "P1")
    # Vendor B: 1 order, 1 customer, completed.
    o4 = _order(db, imp, "C3", status="COMPLETED")
    _item(db, o4, imp, "B", "P3")
    return imp


def test_vendor_aggregates(db):
    _seed(db)
    rows = svc.vendors(db, ALL)
    a = _by_name(rows, "A")
    assert a["distinct_orders"] == 3
    assert a["customers"] == 2          # C1, C2
    assert a["product_count"] == 2      # P1, P2
    assert a["completion_rate"] == round(2 / 3 * 100, 2)  # 2 of 3 completed
    assert a["total_sales"] == 150.0    # 3 * 50

    b = _by_name(rows, "B")
    assert b["distinct_orders"] == 1
    assert b["customers"] == 1
    assert b["completion_rate"] == 100.0


def test_vendor_query_count_is_constant(db):
    """N+1 regression guard: query count must NOT scale with vendor count."""
    imp = _import(db)
    # 12 vendors, each with its own order/customer.
    for i in range(12):
        o = _order(db, imp, f"C{i}", status="COMPLETED")
        _item(db, o, imp, f"V{i}", f"P{i}")

    counter = {"n": 0}

    @event.listens_for(db.bind, "after_cursor_execute")
    def _count(*_a, **_k):  # noqa: ANN001
        counter["n"] += 1

    try:
        rows = svc.vendors(db, ALL)
    finally:
        event.remove(db.bind, "after_cursor_execute", _count)

    assert len(rows) == 12
    # Single grouped statement — the old code would have issued 1 + 2*12 = 25.
    assert counter["n"] == 1, f"expected 1 query, got {counter['n']} (N+1 regression)"


def test_vendor_limit_bounds_rows(db):
    imp = _import(db)
    for i in range(5):
        o = _order(db, imp, f"C{i}")
        _item(db, o, imp, f"V{i}", f"P{i}", line_total=float(100 - i))
    rows = svc.vendors(db, ALL, limit=2)
    assert len(rows) == 2
