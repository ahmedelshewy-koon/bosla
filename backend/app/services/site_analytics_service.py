"""Site Analytics: GA4 Data API reports + GA4↔Bosla order reconciliation.

Every function here does the full round trip — call Google, shape the
response, compute comparisons/joins — so the frontend only ever renders
numbers this module already computed. Nothing is calculated client-side.
"""

from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.order import Order
from app.schemas.ga4 import (
    FunnelStep,
    GA4Row,
    MetricComparison,
    OverviewOut,
    PurchasesRevenueOut,
    ReconciledOrder,
    ReconciliationOut,
    RealtimeOut,
    SiteAnalyticsFilter,
)
from app.services import ga4_service, google_oauth_client
from app.services.analytics_service import growth

_RECONCILIATION_ROW_LIMIT = 10_000  # single-page cap; see docs/API.md limitation note
_SAMPLE_CAP = 200
_REVENUE_TOLERANCE = 0.01

_FUNNEL_STEPS = [
    ("sessions", "session_start"),
    ("product_views", "view_item"),
    ("add_to_cart", "add_to_cart"),
    ("checkouts", "begin_checkout"),
    ("purchases", "purchase"),
]


def _to_float(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _previous_period(date_from, date_to) -> tuple[Any, Any]:
    """Equal-length window immediately preceding [date_from, date_to] —
    same convention as ``analytics_service.previous_period_filter``."""
    span = date_to - date_from
    prev_to = date_from - timedelta(days=1)
    prev_from = prev_to - span
    return prev_from, prev_to


def _date_ranges(f: SiteAnalyticsFilter) -> list[dict[str, str]]:
    ranges = [{"startDate": f.date_from.isoformat(), "endDate": f.date_to.isoformat(), "name": "current"}]
    if f.compare:
        prev_from, prev_to = _previous_period(f.date_from, f.date_to)
        ranges.append({"startDate": prev_from.isoformat(), "endDate": prev_to.isoformat(), "name": "previous"})
    return ranges


def _comparison(current_val: float, previous_val: float | None) -> MetricComparison:
    if previous_val is None:
        return MetricComparison(current=round(current_val, 2))
    return MetricComparison(**growth(current_val, previous_val))


def _totals_by_range(
    access_token: str, property_id: str, metrics: list[str], f: SiteAnalyticsFilter
) -> dict[str, dict[str, float]]:
    """One runReport call returning aggregate totals per named date range."""
    body = {
        "dateRanges": _date_ranges(f),
        "dimensions": [{"name": "dateRange"}],
        "metrics": [{"name": m} for m in metrics],
    }
    data = google_oauth_client.run_report(access_token, property_id, body)
    metric_names = [h["name"] for h in data.get("metricHeaders", [])]
    out: dict[str, dict[str, float]] = {}
    for row in data.get("rows", []):
        range_name = row["dimensionValues"][0]["value"]
        out[range_name] = {
            name: _to_float(mv.get("value"))
            for name, mv in zip(metric_names, row.get("metricValues", []))
        }
    return out


def _dimension_report(
    access_token: str, property_id: str, f: SiteAnalyticsFilter, dimension: str,
    metrics: list[str], limit: int = 25,
) -> list[GA4Row]:
    body = {
        "dateRanges": [{"startDate": f.date_from.isoformat(), "endDate": f.date_to.isoformat()}],
        "dimensions": [{"name": dimension}],
        "metrics": [{"name": m} for m in metrics],
        "limit": limit,
        "orderBys": [{"metric": {"metricName": metrics[0]}, "desc": True}],
    }
    data = google_oauth_client.run_report(access_token, property_id, body)
    dim_names = [h["name"] for h in data.get("dimensionHeaders", [])]
    metric_names = [h["name"] for h in data.get("metricHeaders", [])]
    rows: list[GA4Row] = []
    for r in data.get("rows", []):
        dims = {name: dv.get("value", "") for name, dv in zip(dim_names, r.get("dimensionValues", []))}
        mets = {name: _to_float(mv.get("value")) for name, mv in zip(metric_names, r.get("metricValues", []))}
        rows.append(GA4Row(dimensions=dims, metrics=mets))
    return rows


def _run_dimension(db: Session, f: SiteAnalyticsFilter, dimension: str, metrics: list[str]) -> list[GA4Row]:
    row = ga4_service.require_connected_property(db)
    access_token = ga4_service.get_access_token(db, row)
    return _dimension_report(access_token, row.ga4_property_id, f, dimension, metrics)


# --------------------------------------------------------------------------- #
# Reports
# --------------------------------------------------------------------------- #
def overview(db: Session, f: SiteAnalyticsFilter) -> OverviewOut:
    row = ga4_service.require_connected_property(db)
    access_token = ga4_service.get_access_token(db, row)
    metrics = ["activeUsers", "newUsers", "sessions", "engagementRate", "screenPageViews"]
    totals = _totals_by_range(access_token, row.ga4_property_id, metrics, f)
    current = totals.get("current", {})
    previous = totals.get("previous") if f.compare else None

    def cmp(key: str) -> MetricComparison:
        return _comparison(current.get(key, 0.0), previous.get(key, 0.0) if previous is not None else None)

    return OverviewOut(
        date_from=f.date_from, date_to=f.date_to, compare=f.compare,
        users=cmp("activeUsers"), new_users=cmp("newUsers"), sessions=cmp("sessions"),
        engagement_rate=cmp("engagementRate"), views=cmp("screenPageViews"),
    )


def realtime(db: Session) -> RealtimeOut:
    row = ga4_service.require_connected_property(db)
    access_token = ga4_service.get_access_token(db, row)
    data = google_oauth_client.run_realtime_report(
        access_token, row.ga4_property_id, {"metrics": [{"name": "activeUsers"}]}
    )
    rows = data.get("rows", [])
    active = int(_to_float(rows[0]["metricValues"][0]["value"])) if rows else 0
    return RealtimeOut(active_users=active)


def acquisition(db: Session, f: SiteAnalyticsFilter) -> list[GA4Row]:
    return _run_dimension(db, f, "sessionSourceMedium", ["sessions", "activeUsers", "conversions"])


def campaigns(db: Session, f: SiteAnalyticsFilter) -> list[GA4Row]:
    return _run_dimension(db, f, "sessionCampaignName", ["sessions", "activeUsers", "conversions"])


def geo(db: Session, f: SiteAnalyticsFilter) -> list[GA4Row]:
    return _run_dimension(db, f, "country", ["activeUsers", "sessions"])


def devices(db: Session, f: SiteAnalyticsFilter) -> list[GA4Row]:
    return _run_dimension(db, f, "deviceCategory", ["activeUsers", "sessions"])


def top_pages(db: Session, f: SiteAnalyticsFilter) -> list[GA4Row]:
    return _run_dimension(db, f, "pagePath", ["screenPageViews", "activeUsers"])


def top_products(db: Session, f: SiteAnalyticsFilter) -> list[GA4Row]:
    return _run_dimension(db, f, "itemName", ["itemsViewed", "itemsPurchased", "itemRevenue"])


def ecommerce_funnel(db: Session, f: SiteAnalyticsFilter) -> list[FunnelStep]:
    row = ga4_service.require_connected_property(db)
    access_token = ga4_service.get_access_token(db, row)
    event_names = [event for _, event in _FUNNEL_STEPS]
    body = {
        "dateRanges": [{"startDate": f.date_from.isoformat(), "endDate": f.date_to.isoformat()}],
        "dimensions": [{"name": "eventName"}],
        "metrics": [{"name": "eventCount"}],
        "dimensionFilter": {
            "filter": {"fieldName": "eventName", "inListFilter": {"values": event_names}}
        },
        "limit": len(event_names),
    }
    data = google_oauth_client.run_report(access_token, row.ga4_property_id, body)
    counts: dict[str, int] = {}
    for r in data.get("rows", []):
        name = r["dimensionValues"][0]["value"]
        counts[name] = int(_to_float(r["metricValues"][0]["value"]))

    steps: list[FunnelStep] = []
    previous_count: int | None = None
    for label, event_name in _FUNNEL_STEPS:
        count = counts.get(event_name, 0)
        drop_off = round((1 - count / previous_count) * 100, 2) if previous_count else None
        steps.append(FunnelStep(name=label, event_name=event_name, count=count, drop_off_pct=drop_off))
        previous_count = count
    return steps


def purchases_revenue(db: Session, f: SiteAnalyticsFilter) -> PurchasesRevenueOut:
    row = ga4_service.require_connected_property(db)
    access_token = ga4_service.get_access_token(db, row)
    metrics = ["transactions", "purchaseRevenue", "averagePurchaseRevenue"]
    totals = _totals_by_range(access_token, row.ga4_property_id, metrics, f)
    current = totals.get("current", {})
    previous = totals.get("previous") if f.compare else None

    def cmp(key: str) -> MetricComparison:
        return _comparison(current.get(key, 0.0), previous.get(key, 0.0) if previous is not None else None)

    return PurchasesRevenueOut(
        date_from=f.date_from, date_to=f.date_to, compare=f.compare,
        transactions=cmp("transactions"), revenue=cmp("purchaseRevenue"),
        average_revenue=cmp("averagePurchaseRevenue"),
    )


# --------------------------------------------------------------------------- #
# Reconciliation: GA4 transactionId <-> Bosla order_number
# --------------------------------------------------------------------------- #
def _fetch_ga4_transactions(
    access_token: str, property_id: str, f: SiteAnalyticsFilter
) -> dict[str, dict[str, Any]]:
    body = {
        "dateRanges": [{"startDate": f.date_from.isoformat(), "endDate": f.date_to.isoformat()}],
        "dimensions": [{"name": "transactionId"}, {"name": "sessionSourceMedium"}],
        "metrics": [{"name": "purchaseRevenue"}],
        "dimensionFilter": {
            "notExpression": {
                "filter": {
                    "fieldName": "transactionId",
                    "stringFilter": {"matchType": "EXACT", "value": "(not set)"},
                }
            }
        },
        "limit": _RECONCILIATION_ROW_LIMIT,
    }
    data = google_oauth_client.run_report(access_token, property_id, body)
    out: dict[str, dict[str, Any]] = {}
    for r in data.get("rows", []):
        dims = r.get("dimensionValues", [])
        txn_id = (dims[0].get("value") or "").strip() if dims else ""
        if not txn_id:
            continue
        source_medium = dims[1].get("value") if len(dims) > 1 else None
        revenue = _to_float(r["metricValues"][0]["value"]) if r.get("metricValues") else 0.0
        entry = out.setdefault(txn_id, {"revenue": 0.0, "source_medium": source_medium})
        entry["revenue"] += revenue
    return out


def _fetch_bosla_orders(db: Session, f: SiteAnalyticsFilter) -> dict[str, float]:
    start = datetime.combine(f.date_from, time.min, tzinfo=timezone.utc)
    end = datetime.combine(f.date_to, time.min, tzinfo=timezone.utc) + timedelta(days=1)
    rows = db.execute(
        select(Order.order_number, Order.order_total).where(
            Order.order_number.is_not(None),
            Order.created_at_parsed >= start,
            Order.created_at_parsed < end,
        )
    ).all()
    out: dict[str, float] = {}
    for order_number, order_total in rows:
        key = str(order_number).strip()
        if key:
            out[key] = float(order_total) if order_total is not None else 0.0
    return out


def _conversion_by_source(
    access_token: str, property_id: str, f: SiteAnalyticsFilter, ga4_txns: dict[str, dict[str, Any]]
) -> list[GA4Row]:
    sessions_rows = _dimension_report(access_token, property_id, f, "sessionSourceMedium", ["sessions"])
    purchases_by_source: dict[str, dict[str, float]] = {}
    for info in ga4_txns.values():
        source = info.get("source_medium") or "(not set)"
        agg = purchases_by_source.setdefault(source, {"purchases": 0.0, "revenue": 0.0})
        agg["purchases"] += 1
        agg["revenue"] += info["revenue"]

    out: list[GA4Row] = []
    seen_sources: set[str] = set()
    for srow in sessions_rows:
        source = srow.dimensions.get("sessionSourceMedium", "(not set)")
        seen_sources.add(source)
        sessions = srow.metrics.get("sessions", 0.0)
        agg = purchases_by_source.get(source, {"purchases": 0.0, "revenue": 0.0})
        conversion_rate = round(agg["purchases"] / sessions * 100, 2) if sessions else 0.0
        out.append(GA4Row(
            dimensions={"sessionSourceMedium": source},
            metrics={
                "sessions": sessions, "purchases": agg["purchases"],
                "revenue": round(agg["revenue"], 2), "conversion_rate": conversion_rate,
            },
        ))
    # Sources with purchases but no session row in the top-N above (rare edge case).
    for source, agg in purchases_by_source.items():
        if source in seen_sources:
            continue
        out.append(GA4Row(
            dimensions={"sessionSourceMedium": source},
            metrics={"sessions": 0.0, "purchases": agg["purchases"], "revenue": round(agg["revenue"], 2), "conversion_rate": 0.0},
        ))
    return out


def reconciliation(db: Session, f: SiteAnalyticsFilter) -> ReconciliationOut:
    row = ga4_service.require_connected_property(db)
    access_token = ga4_service.get_access_token(db, row)

    ga4_txns = _fetch_ga4_transactions(access_token, row.ga4_property_id, f)
    bosla_orders = _fetch_bosla_orders(db, f)

    matched: list[ReconciledOrder] = []
    missing_from_ga4: list[ReconciledOrder] = []
    missing_from_bosla: list[ReconciledOrder] = []
    revenue_diff_count = 0

    for key in sorted(set(bosla_orders) | set(ga4_txns)):
        bosla_total = bosla_orders.get(key)
        ga4_info = ga4_txns.get(key)
        ga4_revenue = round(ga4_info["revenue"], 2) if ga4_info else None
        source_medium = ga4_info["source_medium"] if ga4_info else None

        if bosla_total is not None and ga4_revenue is not None:
            diff = round(ga4_revenue - bosla_total, 2)
            if abs(diff) > _REVENUE_TOLERANCE:
                revenue_diff_count += 1
            matched.append(ReconciledOrder(
                order_number=key, bosla_total=bosla_total, ga4_revenue=ga4_revenue,
                difference=diff, source_medium=source_medium,
            ))
        elif bosla_total is not None:
            missing_from_ga4.append(ReconciledOrder(
                order_number=key, bosla_total=bosla_total, ga4_revenue=None,
                difference=None, source_medium=None,
            ))
        else:
            missing_from_bosla.append(ReconciledOrder(
                order_number=key, bosla_total=None, ga4_revenue=ga4_revenue,
                difference=None, source_medium=source_medium,
            ))

    return ReconciliationOut(
        date_from=f.date_from, date_to=f.date_to,
        matched_count=len(matched), missing_from_ga4_count=len(missing_from_ga4),
        missing_from_bosla_count=len(missing_from_bosla), revenue_diff_count=revenue_diff_count,
        matched=matched[:_SAMPLE_CAP], missing_from_ga4=missing_from_ga4[:_SAMPLE_CAP],
        missing_from_bosla=missing_from_bosla[:_SAMPLE_CAP],
        conversion_by_source=_conversion_by_source(access_token, row.ga4_property_id, f, ga4_txns),
    )
