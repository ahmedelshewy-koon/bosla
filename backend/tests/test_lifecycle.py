"""Customer Lifecycle acceptance scenarios (spec section 6.5).

Each mandatory scenario from the phase spec has a direct test. The analysis
period P is June 2026; the auto-generated comparison period is May 2026.
"""

from __future__ import annotations

from datetime import datetime

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database.session import Base
from app.models.imports import Import
from app.models.order import Order
from app.models.order_item import OrderItem
from app.schemas.lifecycle import CohortScope, LifecycleFilter
from app.services import lifecycle_service as svc

JUNE = LifecycleFilter(
    date_from=datetime(2026, 6, 1),
    date_to=datetime(2026, 6, 30, 23, 59, 59),
)


@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _import(db, deleted: bool = False) -> Import:
    imp = Import(
        original_filename="t.xlsx", stored_filename="x", file_hash="H",
        file_size=1, file_type="xlsx", status="COMPLETED",
        deleted_at=datetime(2026, 1, 1) if deleted else None,
    )
    db.add(imp)
    db.flush()
    return imp


_SEQ = iter(range(1, 100000))


def _order(db, imp, customer, dt, *, total=100.0, status="COMPLETED",
           has_time=True, number=None, product=None):
    o = Order(
        import_id=imp.id,
        order_number=number or f"O{next(_SEQ)}",
        customer_key=customer,
        created_at_parsed=dt,
        has_valid_time=has_time,
        order_status_normalized=status,
        order_total=total,
        total_source="original" if total is not None else "missing",
    )
    db.add(o)
    db.flush()
    if product:
        db.add(OrderItem(order_id=o.id, import_id=imp.id, product_name=product))
        db.flush()
    return o


def _segment_of(summary: dict, name: str) -> dict:
    return summary["segments"][name]


# --------------------------------------------------------------------------- #
# Scenarios 1–5: core classification
# --------------------------------------------------------------------------- #
def test_1_first_purchase_in_june_is_new_only(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 6, 5))
    s = svc.summary(db, JUNE)
    assert _segment_of(s, "new")["count"] == 1
    assert _segment_of(s, "existing")["count"] == 0
    assert _segment_of(s, "reactivated")["count"] == 0


def test_2_small_gap_is_existing_not_reactivated(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 5, 25))
    _order(db, imp, "C1", datetime(2026, 6, 10))  # gap 16 days < 30
    s = svc.summary(db, JUNE)
    assert _segment_of(s, "existing")["count"] == 1
    assert _segment_of(s, "reactivated")["count"] == 0
    assert _segment_of(s, "new")["count"] == 0


def test_3_reactivated_with_previous_return_gap(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 4, 1))
    _order(db, imp, "C1", datetime(2026, 6, 10))  # gap 70 days >= 30
    s = svc.summary(db, JUNE)
    assert _segment_of(s, "reactivated")["count"] == 1
    assert _segment_of(s, "existing")["count"] == 0

    moves = svc.movements(db, JUNE, "reactivated")
    item = moves["items"][0]
    assert item["previous_last_purchase_at"] == "2026-04-01T00:00:00"
    assert item["reactivated_at"] == "2026-06-10T00:00:00"
    assert item["gap_days"] == 70


def test_4_purchase_in_may_not_june_is_lost(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 5, 10), total=250.0)
    s = svc.summary(db, JUNE)
    assert _segment_of(s, "lost")["count"] == 1
    assert _segment_of(s, "lost")["revenue_at_risk"] == 250.0
    moves = svc.movements(db, JUNE, "lost")
    assert moves["items"][0]["revenue_at_risk"] == 250.0


def test_5_purchase_in_may_and_june_is_retained(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 5, 10))
    _order(db, imp, "C1", datetime(2026, 6, 10))
    s = svc.summary(db, JUNE)
    assert _segment_of(s, "retained")["count"] == 1
    assert s["totals"]["retention_rate"] == 100.0
    assert s["totals"]["churn_rate"] == 0.0


# --------------------------------------------------------------------------- #
# Scenario 6: null-safe denominators
# --------------------------------------------------------------------------- #
def test_6_empty_comparison_cohort_gives_null_rates(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 6, 5))  # nothing in May
    s = svc.summary(db, JUNE)
    assert s["totals"]["retention_rate"] is None
    assert s["totals"]["churn_rate"] is None
    assert s["totals"]["customers_in_comparison"] == 0


# --------------------------------------------------------------------------- #
# Scenario 7: multi-row orders count once
# --------------------------------------------------------------------------- #
def test_7_multi_item_order_counts_once(db):
    imp = _import(db)
    o = _order(db, imp, "C1", datetime(2026, 6, 5), product="P1")
    db.add(OrderItem(order_id=o.id, import_id=imp.id, product_name="P2"))
    db.add(OrderItem(order_id=o.id, import_id=imp.id, product_name="P3"))
    db.flush()
    moves = svc.movements(db, JUNE, "new")
    assert moves["items"][0]["orders"] == 1


# --------------------------------------------------------------------------- #
# Scenarios 8–9: peak hour honesty with date-only rows
# --------------------------------------------------------------------------- #
def test_8_all_date_only_rows_give_null_peak_hour(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 6, 5), has_time=False)
    _order(db, imp, "C1", datetime(2026, 6, 8), has_time=False)
    d = svc.customer_lifecycle(db, JUNE, "C1")
    assert d["peak_hour"] is None
    assert d["time_data_available"] is False
    assert d["best_weekday"] is not None  # weekday still works from dates


def test_9_date_only_rows_excluded_from_hour_analysis_only(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 6, 5, 14, 30), has_time=True)
    _order(db, imp, "C1", datetime(2026, 6, 6, 14, 10), has_time=True)
    _order(db, imp, "C1", datetime(2026, 6, 7), has_time=False)  # midnight, date-only
    d = svc.customer_lifecycle(db, JUNE, "C1")
    assert d["peak_hour"]["hour"] == 14  # not 0
    assert d["hour_sample_size"] == 2
    assert d["weekday_sample_size"] == 3


# --------------------------------------------------------------------------- #
# Scenario 10: soft-deleted imports have no effect
# --------------------------------------------------------------------------- #
def test_10_soft_deleted_import_excluded_from_history(db):
    live = _import(db)
    dead = _import(db, deleted=True)
    _order(db, dead, "C1", datetime(2026, 1, 5))   # only purchase before June
    _order(db, live, "C1", datetime(2026, 6, 5))
    s = svc.summary(db, JUNE)
    # History in the deleted import must not make the customer "existing".
    assert _segment_of(s, "new")["count"] == 1
    assert _segment_of(s, "existing")["count"] == 0


# --------------------------------------------------------------------------- #
# Scenarios 11–12: cohort scope
# --------------------------------------------------------------------------- #
def test_11_global_scope_never_relabels_as_new(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 1, 5), product="OldBrand")
    _order(db, imp, "C1", datetime(2026, 6, 5), product="NewBrand")
    f = JUNE.model_copy(update={"product_name": "NewBrand",
                                "cohort_scope": CohortScope.GLOBAL})
    s = svc.summary(db, f)
    assert _segment_of(s, "new")["count"] == 0
    assert (_segment_of(s, "reactivated")["count"]
            + _segment_of(s, "existing")["count"]) == 1


def test_12_filtered_scope_allows_new_to_scope(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 1, 5), product="OldBrand")
    _order(db, imp, "C1", datetime(2026, 6, 5), product="NewBrand")
    f = JUNE.model_copy(update={"product_name": "NewBrand",
                                "cohort_scope": CohortScope.FILTERED})
    s = svc.summary(db, f)
    assert _segment_of(s, "new")["count"] == 1


# --------------------------------------------------------------------------- #
# Scenario 13: points orders — qualifying but no revenue
# --------------------------------------------------------------------------- #
def test_13_points_order_has_no_revenue_but_counts(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 6, 5), total=None)  # points: no money
    s = svc.summary(db, JUNE)
    assert _segment_of(s, "new")["count"] == 1
    assert _segment_of(s, "new")["revenue"] == 0.0


# --------------------------------------------------------------------------- #
# Active / Inactive and trends
# --------------------------------------------------------------------------- #
def test_active_inactive_as_of_period_end(db):
    imp = _import(db)
    _order(db, imp, "C_active", datetime(2026, 6, 20))
    _order(db, imp, "C_inactive", datetime(2025, 12, 1))
    f = JUNE.model_copy(update={"inactivity_days": 90})
    s = svc.summary(db, f)
    assert s["active"]["count"] == 1
    assert s["inactive"]["count"] == 1
    active = svc.movements(db, f, "active")
    assert active["items"][0]["customer_key"] == "C_active"
    inactive = svc.movements(db, f, "inactive")
    assert inactive["items"][0]["customer_key"] == "C_inactive"


def test_trends_monthly_classification_and_retention(db):
    imp = _import(db)
    # C1: new in April, retained in May (gap 25 < 30 → existing), lost in June.
    _order(db, imp, "C1", datetime(2026, 4, 10))
    _order(db, imp, "C1", datetime(2026, 5, 5))
    # C2: new in May, retained in June.
    _order(db, imp, "C2", datetime(2026, 5, 15))
    _order(db, imp, "C2", datetime(2026, 6, 15))
    f = LifecycleFilter(date_from=datetime(2026, 4, 1),
                        date_to=datetime(2026, 6, 30, 23, 59, 59))
    t = svc.trends(db, f, "month")
    buckets = {b["bucket"][:7]: b for b in t["buckets"]}
    assert buckets["2026-04"]["new"] == 1
    assert buckets["2026-04"]["retained"] is None  # nothing before range
    assert buckets["2026-05"]["new"] == 1
    assert buckets["2026-05"]["existing"] == 1     # C1, gap 25 < 30
    assert buckets["2026-05"]["retained"] == 1     # C1 present in Apr + May
    assert buckets["2026-06"]["retained"] == 1     # C2
    assert buckets["2026-06"]["lost"] == 1         # C1
    assert buckets["2026-06"]["retention_rate"] == 50.0
    assert buckets["2026-06"]["churn_rate"] == 50.0


def test_response_contract_fields(db):
    imp = _import(db)
    _order(db, imp, "C1", datetime(2026, 6, 5))
    s = svc.summary(db, JUNE)
    for field in ("filter_context", "period", "comparison_period",
                  "business_timezone", "as_of", "data_version",
                  "cohort_scope", "reactivation_gap_days", "inactivity_days"):
        assert field in s, field
    assert s["period"]["start"] == "2026-06-01T00:00:00"
    assert s["comparison_period"]["end"] == "2026-05-31T23:59:59"
