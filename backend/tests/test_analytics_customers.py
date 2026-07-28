"""Customer table pagination — boundaries, caps, stable sort, segment parity.

Locks in the server-side pagination added to ``/customers``: the page slice,
sort, and segment filter run in SQL, must match the unpaginated
``list_customers`` ground truth, and the query count must not scale with the
number of customers.
"""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database.session import Base
from app.models.imports import Import
from app.models.order import Order
from app.schemas.filters import AnalyticsFilter
from app.services import customer_analytics as C
from app.services.incomplete_service import _now

ALL = AnalyticsFilter(sales_status_scope="all")
_SEQ = iter(range(1, 1_000_000))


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


def _order(db, imp, customer, total, dt):
    o = Order(
        import_id=imp.id, order_number=f"O{next(_SEQ)}", customer_key=customer,
        created_at_parsed=dt, has_valid_time=True,
        order_status_normalized="COMPLETED", order_total=total,
        profit=total / 2, total_source="original",
    )
    db.add(o)
    db.flush()
    return o


def _keys_all_pages(db, f, segment="all", page_size=10, **kw):
    got, page = [], 1
    while True:
        res = C.list_customers_page(db, f, segment, page=page, page_size=page_size, **kw)
        got.extend(res["items"])
        if page >= res["pages"] or not res["items"]:
            break
        page += 1
    return got, res["total"]


def test_pagination_boundaries_and_metadata(db):
    imp = _import(db)
    for i in range(25):
        _order(db, imp, f"C{i:02d}", total=float(i + 1), dt=datetime(2026, 6, 5))
    res = C.list_customers_page(db, ALL, page=1, page_size=10)
    assert res["total"] == 25
    assert res["pages"] == 3
    assert res["page"] == 1
    assert len(res["items"]) == 10
    # last page has the remainder
    last = C.list_customers_page(db, ALL, page=3, page_size=10)
    assert len(last["items"]) == 5


def test_page_size_is_capped(db):
    imp = _import(db)
    for i in range(5):
        _order(db, imp, f"C{i}", total=float(i + 1), dt=datetime(2026, 6, 5))
    res = C.list_customers_page(db, ALL, page=1, page_size=10_000)
    assert res["page_size"] == C.CUSTOMERS_PAGE_SIZE_MAX


def test_stable_sort_matches_unpaginated(db):
    imp = _import(db)
    # descending totals; two customers tied to exercise the key tiebreak
    _order(db, imp, "C1", total=100.0, dt=datetime(2026, 6, 1))
    _order(db, imp, "C2", total=50.0, dt=datetime(2026, 6, 1))
    _order(db, imp, "C3", total=50.0, dt=datetime(2026, 6, 1))
    _order(db, imp, "C4", total=10.0, dt=datetime(2026, 6, 1))
    paged, total = _keys_all_pages(db, ALL, page_size=2)
    got_keys = [c["customer_key"] for c in paged]
    # total_purchases desc, then key asc for ties (C2 before C3)
    assert got_keys == ["C1", "C2", "C3", "C4"]
    assert total == 4
    # values identical to the unpaginated ground truth
    truth = {c["customer_key"]: c for c in C.list_customers(db, ALL)}
    for c in paged:
        assert truth[c["customer_key"]] == c


def test_segment_predicate_matches_labeler_with_date_from(db):
    """The SQL segment filter must select exactly the rows the Python labeler
    tags, for every segment. (Note: with date_from acting as an order filter, a
    customer's in-window first purchase is always >= date_from, so all are
    labeled "new" — this asserts parity with that existing behavior, whatever it
    is, rather than hardcoding.)"""
    imp = _import(db)
    _order(db, imp, "C1", total=100.0, dt=datetime(2026, 6, 10))
    _order(db, imp, "C2", total=100.0, dt=datetime(2026, 5, 1))
    _order(db, imp, "C2", total=100.0, dt=datetime(2026, 6, 15))
    _order(db, imp, "C3", total=100.0, dt=datetime(2026, 6, 20))
    f = AnalyticsFilter(sales_status_scope="all", date_from=datetime(2026, 6, 1))
    truth = C.list_customers(db, f)
    for seg in ("all", "new", "returning", "active", "inactive"):
        expected = {c["customer_key"] for c in truth if seg == "all" or c["segment"] == seg}
        got, total = _keys_all_pages(db, f, seg)
        assert {c["customer_key"] for c in got} == expected, f"segment {seg} mismatch"
        assert total == len(expected)


def test_segment_active_inactive_via_inactivity_days(db):
    imp = _import(db)
    now = _now()
    # C_active last purchase 5 days ago; C_inactive 90 days ago
    _order(db, imp, "ACT", total=100.0, dt=now - timedelta(days=5))
    _order(db, imp, "INACT", total=100.0, dt=now - timedelta(days=90))
    act, _ = _keys_all_pages(db, ALL, "active", inactivity_days=30)
    inact, _ = _keys_all_pages(db, ALL, "inactive", inactivity_days=30)
    assert [c["customer_key"] for c in act] == ["ACT"]
    assert [c["customer_key"] for c in inact] == ["INACT"]
    # parity with the labeler on the unpaginated path
    truth = C.list_customers(db, ALL, inactivity_days=30)
    assert {c["customer_key"] for c in truth if c["segment"] == "inactive"} == {"INACT"}


def test_query_count_constant_regardless_of_customers(db):
    imp = _import(db)
    for i in range(50):
        _order(db, imp, f"C{i:03d}", total=float(i + 1), dt=datetime(2026, 6, 5))

    counter = {"n": 0}

    @event.listens_for(db.bind, "after_cursor_execute")
    def _count(*_a, **_k):  # noqa: ANN001
        counter["n"] += 1

    try:
        res = C.list_customers_page(db, ALL, page=1, page_size=10)
    finally:
        event.remove(db.bind, "after_cursor_execute", _count)

    assert len(res["items"]) == 10
    assert res["total"] == 50
    # agg-count + page-select + display-names = 3; must not grow with row count.
    assert counter["n"] <= 3, f"expected <=3 queries, got {counter['n']}"
