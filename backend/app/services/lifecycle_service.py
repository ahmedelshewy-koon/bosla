"""Customer Lifecycle Intelligence (backend-owned, section: next phase).

All segment membership, counts, rates and comparisons are computed here from
*distinct qualifying orders*: soft-deleted imports excluded, ``SalesStatusScope``
respected, ``customer_key``/``created_at_parsed`` present. The analysis period
``P`` is an inclusive window over ``created_at_parsed``; it limits the *view*,
never the history available to classification.

Definitions (deterministic, tested in tests/test_lifecycle.py):

- New          — first qualifying purchase falls inside P.
- Reactivated  — has a purchase before P and the first purchase inside P comes
                 ``reactivation_gap_days`` or more after the previous purchase.
- Existing     — purchased before P and inside P, but not Reactivated.
- Retained     — purchased in the comparison period C and in P.
- Lost         — purchased in C but not in P (same cohort scope).
                 ``revenue_at_risk`` = revenue in C (documented default).
- Active       — has a qualifying purchase within ``inactivity_days`` ending at
                 P.end. Inactive — appeared historically (≤ P.end) but not Active.

Rates are ``None`` (never 0/∞) when the denominator cohort is empty.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import OrderStatus, SalesStatusScope
from app.models.customer import Customer
from app.models.imports import Import
from app.models.order import Order
from app.models.order_item import OrderItem
from app.schemas.filters import AnalyticsFilter
from app.schemas.lifecycle import CohortScope, LifecycleFilter
from app.services.analytics_service import (
    _active_import_ids,
    _date_bucket,
    _f,
    apply_order_filters,
)

_COMPLETED = OrderStatus.COMPLETED.value

_ENTITY_FILTER_FIELDS = (
    "vendor_name", "product_name", "product_id", "order_status",
    "payment_method", "payment_type", "payment_brand", "country_code",
)


# --------------------------------------------------------------------------- #
# Filter plumbing
# --------------------------------------------------------------------------- #
def _view_filter(f: LifecycleFilter, date_from=None, date_to=None) -> AnalyticsFilter:
    """The full entity/payment filter set with explicit date bounds."""
    base = AnalyticsFilter(**{k: getattr(f, k) for k in AnalyticsFilter.model_fields})
    base.date_from = date_from
    base.date_to = date_to
    return base


def _history_filter(f: LifecycleFilter, date_from=None, date_to=None) -> AnalyticsFilter:
    """Filter used to resolve customer history, honouring ``cohort_scope``."""
    base = _view_filter(f, date_from, date_to)
    if f.cohort_scope == CohortScope.GLOBAL:
        for field in _ENTITY_FILTER_FIELDS:
            setattr(base, field, None)
    return base


def _qualifying(stmt: Select, f: LifecycleFilter, variant: AnalyticsFilter, db: Session) -> Select:
    stmt = apply_order_filters(stmt, variant, db).where(
        Order.customer_key.is_not(None),
        Order.created_at_parsed.is_not(None),
    )
    if f.sales_status_scope == SalesStatusScope.COMPLETED_ONLY:
        stmt = stmt.where(Order.order_status_normalized == _COMPLETED)
    return stmt


def _per_customer(db: Session, f: LifecycleFilter, variant: AnalyticsFilter) -> dict[str, dict]:
    """Per-customer aggregate over distinct qualifying orders for one window."""
    stmt = _qualifying(
        select(
            Order.customer_key,
            func.count(Order.id).label("orders"),
            func.sum(Order.order_total).label("revenue"),
            func.min(Order.created_at_parsed).label("first"),
            func.max(Order.created_at_parsed).label("last"),
        ),
        f, variant, db,
    ).group_by(Order.customer_key)
    return {
        r.customer_key: {
            "orders": r.orders or 0,
            "revenue": _f(r.revenue),
            "first": r.first,
            "last": r.last,
        }
        for r in db.execute(stmt)
    }


# --------------------------------------------------------------------------- #
# Period resolution & response context
# --------------------------------------------------------------------------- #
def _resolve_periods(db: Session, f: LifecycleFilter):
    start, end = f.date_from, f.date_to
    if start is None or end is None:
        row = db.execute(
            _qualifying(
                select(func.min(Order.created_at_parsed), func.max(Order.created_at_parsed)),
                f, _view_filter(f), db,
            )
        ).one()
        start = start or row[0]
        end = end or row[1]
    if start is None or end is None:
        return None, None, None, None

    if f.comparison_start and f.comparison_end:
        comp_start, comp_end = f.comparison_start, f.comparison_end
    else:
        # Previous equal-length window ending just before P starts.
        comp_end = start - timedelta(seconds=1)
        comp_start = comp_end - (end - start)
    return start, end, comp_start, comp_end


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


def _pct(part: int, whole: int) -> float | None:
    """Percentage with a null-safe denominator (never 0 or infinity)."""
    if not whole:
        return None
    return round(part / whole * 100, 2)


def _context(db: Session, f: LifecycleFilter, start, end, comp_start, comp_end) -> dict:
    data_version = db.execute(
        select(func.max(Import.id)).where(Import.deleted_at.is_(None))
    ).scalar() or 0
    return {
        "filter_context": f.model_dump(exclude_none=True, mode="json"),
        "period": {"start": _iso(start), "end": _iso(end)},
        "comparison_period": {"start": _iso(comp_start), "end": _iso(comp_end)},
        "business_timezone": settings.DEFAULT_TIMEZONE,
        "cohort_scope": f.cohort_scope.value,
        "reactivation_gap_days": f.reactivation_gap_days,
        "inactivity_days": f.inactivity_days,
        "as_of": datetime.now(timezone.utc).isoformat(),
        "data_version": data_version,
    }


# --------------------------------------------------------------------------- #
# Classification core
# --------------------------------------------------------------------------- #
def _classify(
    in_period: dict[str, dict],
    history: dict[str, dict],
    gap_days: int,
) -> dict[str, dict[str, dict]]:
    """Split in-period customers into new / existing / reactivated.

    ``history`` holds per-customer aggregates strictly before the period.
    Reactivated wins over Existing when the gap qualifies (spec 6.2).
    """
    segments: dict[str, dict[str, dict]] = {"new": {}, "existing": {}, "reactivated": {}}
    for key, cur in in_period.items():
        past = history.get(key)
        if past is None or past.get("last") is None:
            segments["new"][key] = {**cur}
            continue
        gap = (cur["first"] - past["last"]).days
        record = {
            **cur,
            "previous_last_purchase_at": past["last"],
            "previous_orders": past["orders"],
            "previous_revenue": past["revenue"],
            "reactivated_at": cur["first"],
            "gap_days": gap,
        }
        if gap >= gap_days:
            segments["reactivated"][key] = record
        else:
            segments["existing"][key] = record
    return segments


def _segment_maps(db: Session, f: LifecycleFilter, start, end, comp_start, comp_end):
    """All per-customer maps needed by summary/movements for one period pair."""
    in_period = _per_customer(db, f, _view_filter(f, start, end))
    history = _per_customer(db, f, _history_filter(f, date_to=start - timedelta(seconds=1)))
    comparison = _per_customer(db, f, _view_filter(f, comp_start, comp_end))
    segments = _classify(in_period, history, f.reactivation_gap_days)

    retained = {k: in_period[k] for k in in_period.keys() & comparison.keys()}
    lost = {
        k: {**comparison[k], "revenue_at_risk": comparison[k]["revenue"]}
        for k in comparison.keys() - in_period.keys()
    }
    return in_period, history, comparison, segments, retained, lost


def _active_counts(db: Session, f: LifecycleFilter, end) -> tuple[int, int]:
    """(active, inactive) as of period end, in the cohort-scope-resolved scope."""
    hist = _history_filter(f, date_to=end)
    appeared = db.execute(
        _qualifying(select(func.count(func.distinct(Order.customer_key))), f, hist, db)
    ).scalar() or 0
    active_window = _history_filter(f, date_from=end - timedelta(days=f.inactivity_days), date_to=end)
    active = db.execute(
        _qualifying(select(func.count(func.distinct(Order.customer_key))), f, active_window, db)
    ).scalar() or 0
    return active, max(appeared - active, 0)


# --------------------------------------------------------------------------- #
# Public API — summary
# --------------------------------------------------------------------------- #
def summary(db: Session, f: LifecycleFilter) -> dict:
    start, end, comp_start, comp_end = _resolve_periods(db, f)
    if start is None:
        empty = {"count": 0, "revenue": 0.0, "percentage": None}
        return {
            **_context(db, f, None, None, None, None),
            "segments": {k: dict(empty) for k in
                         ("new", "existing", "reactivated", "retained", "lost")},
            "active": {"count": 0}, "inactive": {"count": 0},
            "totals": {"customers_in_period": 0, "customers_in_comparison": 0,
                       "retention_rate": None, "churn_rate": None},
        }

    in_period, history, comparison, segments, retained, lost = _segment_maps(
        db, f, start, end, comp_start, comp_end
    )

    # Previous-period classification (C vs its own history) for growth figures.
    prev_in = comparison
    prev_history = _per_customer(
        db, f, _history_filter(f, date_to=comp_start - timedelta(seconds=1))
    )
    prev_segments = _classify(prev_in, prev_history, f.reactivation_gap_days)

    total_p = len(in_period)
    total_c = len(comparison)

    def _seg(name: str, members: dict[str, dict]) -> dict:
        prev_count = len(prev_segments.get(name, {})) if name in prev_segments else None
        growth = None
        if prev_count:
            growth = round((len(members) - prev_count) / prev_count * 100, 2)
        return {
            "count": len(members),
            "revenue": round(sum(m["revenue"] for m in members.values()), 2),
            "percentage": _pct(len(members), total_p),
            "previous_count": prev_count,
            "growth_pct": growth,
        }

    active, inactive = _active_counts(db, f, end)

    return {
        **_context(db, f, start, end, comp_start, comp_end),
        "segments": {
            "new": _seg("new", segments["new"]),
            "existing": _seg("existing", segments["existing"]),
            "reactivated": _seg("reactivated", segments["reactivated"]),
            "retained": {
                "count": len(retained),
                "revenue": round(sum(m["revenue"] for m in retained.values()), 2),
                "percentage": _pct(len(retained), total_c),
            },
            "lost": {
                "count": len(lost),
                "revenue_at_risk": round(sum(m["revenue_at_risk"] for m in lost.values()), 2),
                "revenue_at_risk_basis": "comparison_period_revenue",
                "percentage": _pct(len(lost), total_c),
            },
        },
        "active": {"count": active},
        "inactive": {"count": inactive},
        "totals": {
            "customers_in_period": total_p,
            "customers_in_comparison": total_c,
            "retention_rate": _pct(len(retained), total_c),
            "churn_rate": _pct(len(lost), total_c),
        },
    }


# --------------------------------------------------------------------------- #
# Public API — trends
# --------------------------------------------------------------------------- #
_TREND_UNITS = {"month": "month", "week": "week"}


def trends(db: Session, f: LifecycleFilter, group_by: str = "month") -> dict:
    unit = _TREND_UNITS.get(group_by, "month")
    start, end, comp_start, comp_end = _resolve_periods(db, f)
    ctx = _context(db, f, start, end, comp_start, comp_end)
    if start is None:
        return {**ctx, "group_by": group_by, "buckets": []}

    dialect = db.bind.dialect.name
    bucket_col = _date_bucket(Order.created_at_parsed, unit, dialect).label("bucket")

    rows = db.execute(
        _qualifying(
            select(
                bucket_col,
                Order.customer_key,
                func.count(Order.id).label("orders"),
                func.sum(Order.order_total).label("revenue"),
                func.min(Order.created_at_parsed).label("first"),
                func.max(Order.created_at_parsed).label("last"),
            ),
            f, _view_filter(f, start, end), db,
        ).group_by("bucket", Order.customer_key).order_by("bucket")
    ).all()

    # History per customer: first-ever purchase and last purchase before range.
    hist = _per_customer(db, f, _history_filter(f, date_to=start - timedelta(seconds=1)))

    buckets: dict[str, dict] = {}
    presence: dict[str, list[tuple[str, dict]]] = {}
    for r in rows:
        b = r.bucket.isoformat() if isinstance(r.bucket, datetime) else str(r.bucket)
        buckets.setdefault(b, {"bucket": b, "new": 0, "existing": 0, "reactivated": 0,
                               "customers": 0, "revenue": 0.0})
        presence.setdefault(r.customer_key, []).append(
            (b, {"orders": r.orders, "revenue": _f(r.revenue), "first": r.first, "last": r.last})
        )

    ordered = sorted(buckets)
    per_bucket_keys: dict[str, set[str]] = {b: set() for b in ordered}

    for key, entries in presence.items():
        entries.sort(key=lambda e: e[0])
        past = hist.get(key)
        running_last = past["last"] if past else None
        for b, agg in entries:
            per_bucket_keys[b].add(key)
            row = buckets[b]
            row["customers"] += 1
            row["revenue"] = round(row["revenue"] + agg["revenue"], 2)
            if running_last is None:
                row["new"] += 1
            elif (agg["first"] - running_last).days >= f.reactivation_gap_days:
                row["reactivated"] += 1
            else:
                row["existing"] += 1
            running_last = agg["last"]

    out = []
    prev_keys: set[str] | None = None
    for b in ordered:
        row = buckets[b]
        keys = per_bucket_keys[b]
        if prev_keys is None:
            # No presence data before the first bucket → comparison undefined.
            row.update({"retained": None, "lost": None,
                        "retention_rate": None, "churn_rate": None})
        else:
            retained = len(keys & prev_keys)
            lost = len(prev_keys - keys)
            row.update({
                "retained": retained,
                "lost": lost,
                "retention_rate": _pct(retained, len(prev_keys)),
                "churn_rate": _pct(lost, len(prev_keys)),
            })
        prev_keys = keys
        out.append(row)

    return {**ctx, "group_by": group_by, "buckets": out}


# --------------------------------------------------------------------------- #
# Public API — movements (drill-down lists)
# --------------------------------------------------------------------------- #
_SEGMENTS = {"new", "existing", "reactivated", "retained", "lost", "active", "inactive"}


def movements(db: Session, f: LifecycleFilter, segment: str,
              page: int = 1, page_size: int = 25, q: str | None = None) -> dict:
    start, end, comp_start, comp_end = _resolve_periods(db, f)
    ctx = _context(db, f, start, end, comp_start, comp_end)
    if start is None or segment not in _SEGMENTS:
        return {**ctx, "segment": segment, "items": [],
                "total": 0, "page": page, "page_size": page_size, "pages": 0}

    if segment in ("active", "inactive"):
        members = _active_inactive_members(db, f, end, segment)
    else:
        _, _, _, segments, retained, lost = _segment_maps(db, f, start, end, comp_start, comp_end)
        members = {
            "new": segments["new"], "existing": segments["existing"],
            "reactivated": segments["reactivated"], "retained": retained, "lost": lost,
        }[segment]

    names = _display_names(db, f)
    items = []
    for key, m in members.items():
        items.append({
            "customer_key": key,
            "display_name": names.get(key, key),
            "mobile": key if key.isdigit() else None,
            "orders": m.get("orders", 0),
            "revenue": round(m.get("revenue", 0.0), 2),
            "first_purchase": _iso(m.get("first")),
            "last_purchase": _iso(m.get("last")),
            "previous_last_purchase_at": _iso(m.get("previous_last_purchase_at")),
            "reactivated_at": _iso(m.get("reactivated_at")),
            "gap_days": m.get("gap_days"),
            "revenue_at_risk": m.get("revenue_at_risk"),
        })

    if q:
        needle = q.strip().lower()
        items = [i for i in items
                 if needle in (i["display_name"] or "").lower()
                 or needle in (i["customer_key"] or "").lower()]

    items.sort(key=lambda i: i["revenue"], reverse=True)
    total = len(items)
    pages = (total + page_size - 1) // page_size
    page_items = items[(page - 1) * page_size: page * page_size]

    if segment == "lost" and page_items:
        _attach_brands(db, f, comp_start, comp_end, page_items)

    return {**ctx, "segment": segment, "items": page_items,
            "total": total, "page": page, "page_size": page_size, "pages": pages}


def _active_inactive_members(db: Session, f: LifecycleFilter, end, segment: str) -> dict[str, dict]:
    all_hist = _per_customer(db, f, _history_filter(f, date_to=end))
    threshold = end - timedelta(days=f.inactivity_days)
    picked = {}
    for key, m in all_hist.items():
        is_active = m["last"] is not None and m["last"] >= threshold
        if (segment == "active") == is_active:
            picked[key] = m
    return picked


def _display_names(db: Session, f: LifecycleFilter) -> dict[str, str]:
    rows = db.execute(
        select(Customer.customer_key, Customer.display_name, Customer.mobile_normalized)
        .where(Customer.import_id.in_(_active_import_ids(db, f.import_id)))
    ).all()
    return {r[0]: (r[1] or r[2] or r[0]) for r in rows}


def _attach_brands(db: Session, f: LifecycleFilter, comp_start, comp_end,
                   page_items: list[dict]) -> None:
    """Brands/products a lost customer bought in the comparison period."""
    keys = [i["customer_key"] for i in page_items]
    order_ids = _qualifying(
        select(Order.id), f, _view_filter(f, comp_start, comp_end), db
    ).where(Order.customer_key.in_(keys))
    rows = db.execute(
        select(Order.customer_key, OrderItem.brand_name, OrderItem.product_name)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(Order.id.in_(order_ids))
    ).all()
    brands: dict[str, set] = {}
    products: dict[str, set] = {}
    for key, brand, product in rows:
        if brand:
            brands.setdefault(key, set()).add(brand)
        if product:
            products.setdefault(key, set()).add(product)
    for item in page_items:
        item["brands"] = sorted(brands.get(item["customer_key"], set()))[:5]
        item["products"] = sorted(products.get(item["customer_key"], set()))[:5]


# --------------------------------------------------------------------------- #
# Public API — per-customer lifecycle detail (weekday / peak hour / history)
# --------------------------------------------------------------------------- #
def customer_lifecycle(db: Session, f: LifecycleFilter, customer_key: str) -> dict:
    start, end, comp_start, comp_end = _resolve_periods(db, f)
    ctx = _context(db, f, start, end, comp_start, comp_end)

    detail_f = f.model_copy()
    detail_f.customer_key = customer_key

    segment = None
    prev_last = gap_days = reactivated_at = None
    if start is not None:
        in_p = _per_customer(db, detail_f, _view_filter(detail_f, start, end))
        hist_f = _history_filter(f, date_to=start - timedelta(seconds=1))
        hist_f.customer_key = customer_key
        hist = _per_customer(db, detail_f, hist_f)
        segs = _classify(in_p, hist, f.reactivation_gap_days)
        for name, members in segs.items():
            if customer_key in members:
                segment = name
                m = members[customer_key]
                prev_last = m.get("previous_last_purchase_at")
                gap_days = m.get("gap_days")
                reactivated_at = m.get("reactivated_at")
                break

    dialect = db.bind.dialect.name
    scope_f = _history_filter(f)  # full history in cohort scope
    scope_f.customer_key = customer_key

    if dialect == "postgresql":
        weekday_col = func.extract("dow", Order.created_at_parsed)
        hour_col = func.extract("hour", Order.created_at_parsed)
    else:
        weekday_col = func.strftime("%w", Order.created_at_parsed)
        hour_col = func.strftime("%H", Order.created_at_parsed)

    weekday_rows = db.execute(
        _qualifying(
            select(weekday_col.label("wd"),
                   func.count(Order.id).label("orders"),
                   func.sum(Order.order_total).label("revenue")),
            f, scope_f, db,
        ).group_by("wd")
    ).all()
    hour_rows = db.execute(
        _qualifying(
            select(hour_col.label("hr"),
                   func.count(Order.id).label("orders"),
                   func.sum(Order.order_total).label("revenue")),
            f, scope_f, db,
        ).where(Order.has_valid_time.is_(True)).group_by("hr")
    ).all()

    def _best(rows):
        # Deterministic tie-break: orders desc, revenue desc, smallest value.
        ranked = sorted(
            ((int(r[0]), r[1] or 0, _f(r[2])) for r in rows if r[0] is not None),
            key=lambda t: (-t[1], -t[2], t[0]),
        )
        return ranked[0] if ranked else None

    best_wd = _best(weekday_rows)
    best_hr = _best(hour_rows)
    weekday_sample = sum(r[1] or 0 for r in weekday_rows)
    hour_sample = sum(r[1] or 0 for r in hour_rows)

    return {
        **ctx,
        "customer_key": customer_key,
        "segment": segment,
        "previous_last_purchase_at": _iso(prev_last),
        "reactivated_at": _iso(reactivated_at),
        "gap_days": gap_days,
        "best_weekday": None if best_wd is None else {
            # 0 = Sunday in both dialect branches.
            "weekday": best_wd[0], "orders": best_wd[1], "revenue": round(best_wd[2], 2),
        },
        "weekday_sample_size": weekday_sample,
        "peak_hour": None if best_hr is None else {
            "hour": best_hr[0], "orders": best_hr[1], "revenue": round(best_hr[2], 2),
        },
        "time_data_available": best_hr is not None,
        "hour_sample_size": hour_sample,
    }
