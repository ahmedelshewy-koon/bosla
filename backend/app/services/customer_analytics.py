"""Customer analytics: list, segments, rankings and per-customer detail (section 23)."""

from __future__ import annotations

from datetime import timedelta
from math import ceil

from sqlalchemy import false, func, or_, select
from sqlalchemy.orm import Session

from app.core.constants import OrderStatus
from app.models.customer import Customer
from app.models.order import Order
from app.models.order_item import OrderItem
from app.schemas.filters import AnalyticsFilter
from app.services.analytics_service import _active_import_ids, _f, apply_order_filters
from app.services.incomplete_service import _now

_COMPLETED = OrderStatus.COMPLETED.value

# Default / hard-capped page size for the paginated customer table. The cap is
# enforced at the route layer (Query(le=...)) as well, but is duplicated here so
# any internal caller is bounded too.
CUSTOMERS_PAGE_SIZE_DEFAULT = 25
CUSTOMERS_PAGE_SIZE_MAX = 100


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
    out = [_row_to_dict(r, f, now, inactivity_days, key_to_display) for r in rows]
    if segment != "all":
        out = [c for c in out if c["segment"] == segment]
    out.sort(key=lambda c: c["total_purchases"], reverse=True)
    return out


def list_customers_page(
    db: Session,
    f: AnalyticsFilter,
    segment: str = "all",
    inactivity_days: int | None = None,
    page: int = 1,
    page_size: int = CUSTOMERS_PAGE_SIZE_DEFAULT,
) -> dict:
    """Server-paginated customer table.

    Same per-customer figures and segment labels as :func:`list_customers`, but
    the segment filter, the ``total_purchases`` sort and the page slice all run
    in SQL (LIMIT/OFFSET), and display names are looked up only for the page's
    keys. This is the endpoint the customers table uses; :func:`list_customers`
    stays unpaginated for rankings and exports.
    """
    page = max(1, page)
    page_size = max(1, min(page_size, CUSTOMERS_PAGE_SIZE_MAX))
    now = _now()

    agg = (
        apply_order_filters(
            select(
                Order.customer_key.label("key"),
                func.count(Order.id).label("orders"),
                func.sum(Order.order_total).label("purchases"),
                func.sum(Order.profit).label("profit"),
                func.min(Order.created_at_parsed).label("first"),
                func.max(Order.created_at_parsed).label("last"),
            ),
            f,
            db,
        )
        .where(Order.customer_key.is_not(None))
        .group_by(Order.customer_key)
        .subquery()
    )

    stmt = select(agg)
    pred = _segment_predicate(agg, f, now, inactivity_days, segment)
    if pred is not None:
        stmt = stmt.where(pred)

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0

    # Sort matches list_customers (total_purchases desc); a stable tiebreak on the
    # customer key makes pagination deterministic across pages.
    rows = db.execute(
        stmt.order_by(agg.c.purchases.desc().nulls_last(), agg.c.key)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()

    key_to_display = _display_names_for(db, f, [r.key for r in rows])
    items = [_row_to_dict(r, f, now, inactivity_days, key_to_display) for r in rows]
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": ceil(total / page_size) if total else 0,
    }


def _row_to_dict(r, f: AnalyticsFilter, now, inactivity_days, key_to_display: dict) -> dict:
    orders = r.orders or 0
    purchases = _f(r.purchases)
    return {
        "customer_key": r.key,
        "display_name": key_to_display.get(r.key, r.key),
        "mobile": _mobile_of(r.key, key_to_display),
        "orders": orders,
        "total_purchases": round(purchases, 2),
        "average_order": round(purchases / orders, 2) if orders else 0.0,
        "total_profit": round(_f(r.profit), 2),
        "first_purchase": r.first.isoformat() if r.first else None,
        "last_purchase": r.last.isoformat() if r.last else None,
        "segment": _segment(r.first, r.last, f, now, inactivity_days),
    }


def _segment_predicate(agg, f: AnalyticsFilter, now, inactivity_days, segment):
    """SQL predicate selecting exactly the rows :func:`_segment` labels ``segment``.

    Mirrors ``_segment`` branch-for-branch. Returns ``None`` for ``segment='all'``
    (no filter) and a ``false()`` predicate for labels the active branch can never
    produce (so the page is correctly empty rather than mislabelled)."""
    if segment == "all":
        return None
    if inactivity_days:
        # active/inactive by last-purchase age. (now - last).days > N  <=>
        # last <= now - (N+1) days — exact integer-day parity, dialect-agnostic.
        cutoff = now - timedelta(days=inactivity_days + 1)
        if segment == "inactive":
            return agg.c.last <= cutoff
        if segment == "active":
            return or_(agg.c.last > cutoff, agg.c.last.is_(None))
        return false()
    if f.date_from:
        if segment == "new":
            return agg.c.first >= f.date_from
        if segment == "returning":
            return or_(agg.c.first < f.date_from, agg.c.first.is_(None))
        return false()
    # No date_from and no inactivity_days: every row labels as "active".
    return None if segment == "active" else false()


def _display_names(db: Session, f: AnalyticsFilter) -> dict[str, str]:
    rows = db.execute(
        select(Customer.customer_key, Customer.display_name, Customer.mobile_normalized)
        .where(Customer.import_id.in_(_active_import_ids(db, f.import_id)))
    ).all()
    return {r[0]: (r[1] or r[2] or r[0]) for r in rows}


def _display_names_for(db: Session, f: AnalyticsFilter, keys: list[str]) -> dict[str, str]:
    """Display names for just the given customer keys (bounded IN lookup)."""
    if not keys:
        return {}
    rows = db.execute(
        select(Customer.customer_key, Customer.display_name, Customer.mobile_normalized)
        .where(
            Customer.import_id.in_(_active_import_ids(db, f.import_id)),
            Customer.customer_key.in_(keys),
        )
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
