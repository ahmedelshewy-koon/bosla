"""Customer analytics: list, segments, rankings and per-customer detail (section 23)."""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.constants import OrderStatus
from app.models.customer import Customer
from app.models.order import Order
from app.models.order_item import OrderItem
from app.schemas.filters import AnalyticsFilter
from app.services.analytics_service import _active_import_ids, _f, apply_order_filters
from app.services.incomplete_service import _now

_COMPLETED = OrderStatus.COMPLETED.value


def _customer_rows(db: Session, f: AnalyticsFilter):
    base = apply_order_filters(select(Order), f, db).where(
        Order.customer_key.is_not(None)
    ).subquery()
    o = base.c
    return db.execute(
        select(
            o.customer_key.label("key"),
            func.count(o.id).label("orders"),
            func.sum(o.order_total).label("purchases"),
            func.sum(o.profit).label("profit"),
            func.min(o.created_at_parsed).label("first"),
            func.max(o.created_at_parsed).label("last"),
            func.count(func.distinct(func.coalesce(o.order_status_normalized, ""))).label("statuses"),
        ).select_from(base).group_by(o.customer_key)
    ).all()


def list_customers(db: Session, f: AnalyticsFilter, segment: str = "all", inactivity_days: int | None = None) -> list[dict]:
    rows = _customer_rows(db, f)
    key_to_display = _display_names(db, f)
    now = _now()
    out = []
    for r in rows:
        orders = r.orders or 0
        purchases = _f(r.purchases)
        first = r.first
        last = r.last
        segment_label = _segment(first, last, f, now, inactivity_days)
        out.append({
            "customer_key": r.key,
            "display_name": key_to_display.get(r.key, r.key),
            "mobile": _mobile_of(r.key, key_to_display),
            "orders": orders,
            "total_purchases": round(purchases, 2),
            "average_order": round(purchases / orders, 2) if orders else 0.0,
            "total_profit": round(_f(r.profit), 2),
            "first_purchase": first.isoformat() if first else None,
            "last_purchase": last.isoformat() if last else None,
            "segment": segment_label,
        })
    if segment != "all":
        out = [c for c in out if c["segment"] == segment]
    out.sort(key=lambda c: c["total_purchases"], reverse=True)
    return out


def _display_names(db: Session, f: AnalyticsFilter) -> dict[str, str]:
    rows = db.execute(
        select(Customer.customer_key, Customer.display_name, Customer.mobile_normalized)
        .where(Customer.import_id.in_(_active_import_ids(db, f.import_id)))
    ).all()
    return {r[0]: (r[1] or r[2] or r[0]) for r in rows}


def _mobile_of(key: str, names: dict) -> str | None:
    return key if key and key.startswith("9665") else None


def _segment(first, last, f: AnalyticsFilter, now, inactivity_days) -> str:
    """new / returning / active / inactive."""
    if inactivity_days and last:
        if (now - last).days > inactivity_days:
            return "inactive"
        return "active"
    if f.date_from and first:
        if first >= f.date_from:
            return "new"
        return "returning"
    return "active"


def rankings(db: Session, f: AnalyticsFilter, tab: str = "top_spending", limit: int = 20) -> list[dict]:
    customers = list_customers(db, f)
    key = {
        "top_spending": lambda c: c["total_purchases"],
        "most_orders": lambda c: c["orders"],
        "most_active": lambda c: c["orders"],
    }.get(tab, lambda c: c["total_purchases"])
    customers.sort(key=key, reverse=True)
    return customers[:limit]


def customer_detail(db: Session, f: AnalyticsFilter, customer_key: str) -> dict:
    detail_filter = f.model_copy()
    detail_filter.customer_key = customer_key
    base = apply_order_filters(select(Order), detail_filter, db).subquery()
    o = base.c

    kpi = db.execute(
        select(
            func.count(o.id),
            func.sum(o.order_total),
            func.sum(o.profit),
            func.min(o.created_at_parsed),
            func.max(o.created_at_parsed),
            func.count(func.distinct(func.nullif(o.order_status_normalized, _COMPLETED))),
        ).select_from(base)
    ).one()

    completed = db.execute(
        select(func.count(o.id)).select_from(base).where(o.order_status_normalized == _COMPLETED)
    ).scalar() or 0
    total_orders = kpi[0] or 0

    order_ids = select(o.id)
    products = db.execute(
        select(OrderItem.product_name, func.sum(OrderItem.qty), func.sum(OrderItem.line_total))
        .where(OrderItem.order_id.in_(order_ids), OrderItem.product_name.is_not(None))
        .group_by(OrderItem.product_name)
        .order_by(func.sum(OrderItem.line_total).desc().nulls_last())
    ).all()
    vendors = db.execute(
        select(OrderItem.vendor_name, func.sum(OrderItem.line_total))
        .where(OrderItem.order_id.in_(order_ids), OrderItem.vendor_name.is_not(None))
        .group_by(OrderItem.vendor_name)
    ).all()
    payment_methods = db.execute(
        select(o.payment_method, func.count(o.id)).select_from(base)
        .where(o.payment_method.is_not(None)).group_by(o.payment_method)
    ).all()

    first, last = kpi[3], kpi[4]
    avg_days = None
    if first and last and total_orders > 1:
        avg_days = round((last - first).days / (total_orders - 1), 1)

    return {
        "customer_key": customer_key,
        "kpi": {
            "orders": total_orders,
            "total_purchases": round(_f(kpi[1]), 2),
            "total_profit": round(_f(kpi[2]), 2),
            "average_order": round(_f(kpi[1]) / completed, 2) if completed else 0.0,
            "first_purchase": first.isoformat() if first else None,
            "last_purchase": last.isoformat() if last else None,
            "average_days_between": avg_days,
            "completed_orders": completed,
            "incomplete_orders": total_orders - completed,
        },
        "products": [{"product_name": p[0], "quantity": _f(p[1]), "sales": round(_f(p[2]), 2)} for p in products],
        "vendors": [{"vendor_name": v[0], "sales": round(_f(v[1]), 2)} for v in vendors],
        "payment_methods": [{"method": m[0], "orders": m[1]} for m in payment_methods],
    }
