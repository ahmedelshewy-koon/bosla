"""Analytics engine — the backend source of truth for every dashboard number.

All figures come from the persisted ``orders`` / ``order_items`` / ``customers``
tables (never from the browser). Soft-deleted imports and orders are always
excluded. Vendor/product breakdowns aggregate at the *item* level; payment,
customer, status and KPI figures aggregate at the *order* level.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import Select, and_, case, distinct, func, literal, or_, select
from sqlalchemy.orm import Session

from app.core.constants import (
    DEFAULT_INCOMPLETE_STATUSES,
    LOYALTY_POINTS_LABEL,
    NOT_AVAILABLE_AR,
    OrderStatus,
    SalesStatusScope,
)
from app.models.customer import Customer
from app.models.data_quality import DataQualityIssue
from app.models.imports import Import
from app.models.order import Order
from app.models.order_item import OrderItem
from app.schemas.filters import AnalyticsFilter
from app.utils.country import country_from_phone
from app.utils.payment import loyalty_points_sql


# --------------------------------------------------------------------------- #
# Filter application
# --------------------------------------------------------------------------- #
def _active_import_ids(db: Session, filter_import_id: int | None) -> Select:
    stmt = select(Import.id).where(Import.deleted_at.is_(None))
    if filter_import_id:
        stmt = stmt.where(Import.id == filter_import_id)
    return stmt


def apply_order_filters(stmt: Select, f: AnalyticsFilter, db: Session) -> Select:
    stmt = stmt.where(
        Order.deleted_at.is_(None),
        Order.import_id.in_(_active_import_ids(db, f.import_id)),
    )
    if f.date_from:
        stmt = stmt.where(Order.created_at_parsed >= f.date_from)
    if f.date_to:
        stmt = stmt.where(Order.created_at_parsed <= f.date_to)
    if f.customer_key:
        stmt = stmt.where(Order.customer_key == f.customer_key)
    if f.order_status:
        stmt = stmt.where(Order.order_status_normalized == f.order_status)
    if f.payment_method:
        stmt = stmt.where(Order.payment_method == f.payment_method)
    if f.payment_type:
        stmt = stmt.where(Order.payment_type == f.payment_type)
    if f.payment_brand:
        stmt = stmt.where(Order.payment_brand == f.payment_brand)
    # Item-level filters via EXISTS.
    if f.vendor_name:
        stmt = stmt.where(
            select(OrderItem.id)
            .where(OrderItem.order_id == Order.id, OrderItem.vendor_name == f.vendor_name)
            .exists()
        )
    if f.product_name:
        stmt = stmt.where(
            select(OrderItem.id)
            .where(OrderItem.order_id == Order.id, OrderItem.product_name == f.product_name)
            .exists()
        )
    if f.product_id:
        stmt = stmt.where(
            select(OrderItem.id)
            .where(OrderItem.order_id == Order.id, OrderItem.product_id == f.product_id)
            .exists()
        )
    # Country is derived from each customer's phone (section 12), not stored on the
    # order — resolve the matching customer keys in Python and constrain by them so
    # the whole dashboard can be sliced by the buyer's country.
    if f.country_code:
        stmt = stmt.where(Order.customer_key.in_(_keys_for_country(db, f)))
    return stmt


def _order_id_subquery(db: Session, f: AnalyticsFilter):
    return apply_order_filters(select(Order.id), f, db).subquery()


def _f(value) -> float:
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


# --------------------------------------------------------------------------- #
# Summary KPIs (section 21)
# --------------------------------------------------------------------------- #
_COMPLETED = OrderStatus.COMPLETED.value
_CANCELLED = OrderStatus.CANCELLED.value


def summary(db: Session, f: AnalyticsFilter) -> dict:
    base = apply_order_filters(select(Order), f, db).subquery()
    o = base.c

    def _completed_sum(col):
        return func.sum(case((o.order_status_normalized == _COMPLETED, col), else_=0))

    completed_orders = func.count(distinct(case((o.order_status_normalized == _COMPLETED, o.id))))

    row = db.execute(
        select(
            func.count(o.id).label("distinct_orders"),
            completed_orders.label("completed_orders"),
            func.count(distinct(case((o.order_status_normalized != _COMPLETED, o.id)))).label("non_completed"),
            func.count(distinct(case((o.order_status_normalized == _CANCELLED, o.id)))).label("cancelled_orders"),
            _completed_sum(o.order_total).label("completed_sales"),
            func.sum(o.order_total).label("all_sales"),
            _completed_sum(o.profit).label("completed_profit"),
            func.sum(o.profit).label("all_profit"),
            _completed_sum(o.total_cost).label("completed_cost"),
            func.sum(o.total_cost).label("all_cost"),
            _completed_sum(o.total_qty).label("completed_qty"),
            func.sum(o.total_qty).label("all_qty"),
            func.count(distinct(o.customer_key)).label("distinct_customers"),
        ).select_from(base)
    ).one()

    # Profit, cost and quantity follow the same status scope as sales so that
    # profit margin (= profit / sales) stays coherent (never > 100% by mismatch).
    scope_completed = f.sales_status_scope == SalesStatusScope.COMPLETED_ONLY
    total_sales = _f(row.completed_sales) if scope_completed else _f(row.all_sales)
    profit = _f(row.completed_profit) if scope_completed else _f(row.all_profit)
    total_cost = _f(row.completed_cost) if scope_completed else _f(row.all_cost)
    total_qty = _f(row.completed_qty) if scope_completed else _f(row.all_qty)
    distinct_orders = row.distinct_orders or 0
    completed = row.completed_orders or 0
    non_completed = row.non_completed or 0
    cancelled = row.cancelled_orders or 0

    incomplete_statuses = DEFAULT_INCOMPLETE_STATUSES
    incomplete_stmt = apply_order_filters(select(Order), f, db).where(
        Order.order_status_normalized.in_(incomplete_statuses)
    ).subquery()
    inc = db.execute(
        select(
            func.count(incomplete_stmt.c.id),
            func.sum(incomplete_stmt.c.order_total),
        )
    ).one()
    incomplete_count = inc[0] or 0
    incomplete_value = _f(inc[1])

    avg_order_value = (total_sales / completed) if completed else 0.0
    profit_margin = (profit / total_sales * 100) if total_sales else 0.0

    new_customers, returning_customers = _customer_segments(db, f)

    issues_count = db.execute(
        select(func.count(DataQualityIssue.id)).where(
            DataQualityIssue.import_id.in_(_active_import_ids(db, f.import_id)),
            DataQualityIssue.is_resolved.is_(False),
        )
    ).scalar() or 0

    return {
        "total_sales": round(total_sales, 2),
        "distinct_orders": distinct_orders,
        "average_order_value": round(avg_order_value, 2),
        "total_profit": round(profit, 2),
        "profit_margin": round(profit_margin, 2),
        "distinct_customers": row.distinct_customers or 0,
        "new_customers": new_customers,
        "returning_customers": returning_customers,
        "completed_order_rate": round(completed / distinct_orders * 100, 2) if distinct_orders else 0.0,
        "incomplete_order_rate": round(incomplete_count / distinct_orders * 100, 2) if distinct_orders else 0.0,
        "cancellation_rate": round(cancelled / distinct_orders * 100, 2) if distinct_orders else 0.0,
        "data_quality_issue_count": issues_count,
        "incomplete_order_value": round(incomplete_value, 2),
        "total_quantity": round(total_qty, 2),
        "total_cost": round(total_cost, 2),
        "completed_orders": completed,
        "incomplete_orders": incomplete_count,
        "sales_status_scope": f.sales_status_scope.value,
    }


def _customer_segments(db: Session, f: AnalyticsFilter) -> tuple[int, int]:
    """New vs returning customers relative to the selected period (section 21)."""
    if not f.date_from:
        # Without a period, "new" is undefined → count all distinct as new.
        total = db.execute(
            apply_order_filters(select(func.count(distinct(Order.customer_key))), f, db)
        ).scalar() or 0
        return total, 0

    period_customers = select(distinct(Order.customer_key)).where(
        Order.customer_key.is_not(None)
    )
    period_customers = apply_order_filters(period_customers, f, db)
    period_keys = {r[0] for r in db.execute(period_customers).all()}

    if not period_keys:
        return 0, 0

    # Customers who purchased strictly before the period.
    before = db.execute(
        select(distinct(Order.customer_key)).where(
            Order.deleted_at.is_(None),
            Order.import_id.in_(_active_import_ids(db, f.import_id)),
            Order.created_at_parsed < f.date_from,
            Order.customer_key.in_(period_keys),
        )
    ).all()
    returning_keys = {r[0] for r in before}
    returning = len(returning_keys)
    new = len(period_keys) - returning
    return new, returning


# --------------------------------------------------------------------------- #
# Trends (section 22)
# --------------------------------------------------------------------------- #
_TRUNC = {
    "hourly": "hour",
    "daily": "day",
    "weekly": "week",
    "monthly": "month",
    "yearly": "year",
}


_SQLITE_STRFTIME = {
    "hour": "%Y-%m-%d %H:00:00",
    "day": "%Y-%m-%d",
    "week": "%Y-W%W",
    "month": "%Y-%m-01",
    "year": "%Y-01-01",
}


def _date_bucket(col, unit: str, dialect: str):
    """Portable date truncation: ``date_trunc`` on Postgres, ``strftime`` on SQLite."""
    if dialect == "postgresql":
        return func.date_trunc(unit, col)
    return func.strftime(_SQLITE_STRFTIME.get(unit, "%Y-%m-%d"), col)


def trends(db: Session, f: AnalyticsFilter, group_by: str = "daily") -> list[dict]:
    trunc = _TRUNC.get(group_by, "day")
    base = apply_order_filters(select(Order), f, db).where(
        Order.created_at_parsed.is_not(None)
    ).subquery()
    o = base.c
    bucket = _date_bucket(o.created_at_parsed, trunc, db.bind.dialect.name).label("bucket")

    rows = db.execute(
        select(
            bucket,
            func.sum(case((o.order_status_normalized == _COMPLETED, o.order_total), else_=0)).label("sales"),
            func.count(o.id).label("orders"),
            func.sum(o.profit).label("profit"),
            func.count(distinct(o.customer_key)).label("customers"),
            func.sum(o.total_qty).label("qty"),
            func.count(distinct(case((o.order_status_normalized == _COMPLETED, o.id)))).label("completed"),
            func.count(distinct(case((o.order_status_normalized.in_(DEFAULT_INCOMPLETE_STATUSES), o.id)))).label("incomplete"),
        ).select_from(base).group_by(bucket).order_by(bucket)
    ).all()

    return [
        {
            "period": (r.bucket if isinstance(r.bucket, str) else r.bucket.isoformat()) if r.bucket else None,
            "sales": round(_f(r.sales), 2),
            "orders": r.orders or 0,
            "profit": round(_f(r.profit), 2),
            "customers": r.customers or 0,
            "quantity": round(_f(r.qty), 2),
            "completed": r.completed or 0,
            "incomplete": r.incomplete or 0,
            "average_order_value": round(_f(r.sales) / r.completed, 2) if r.completed else 0.0,
        }
        for r in rows
    ]


# --------------------------------------------------------------------------- #
# Vendor / product breakdowns (item-level) — sections 24, 25
# --------------------------------------------------------------------------- #
def vendors(db: Session, f: AnalyticsFilter, limit: int | None = None) -> list[dict]:
    order_ids = _order_id_subquery(db, f)
    it = OrderItem
    stmt = (
        select(
            it.vendor_name.label("vendor"),
            func.sum(it.line_total).label("sales"),
            func.count(distinct(it.order_id)).label("orders"),
            func.sum(it.qty).label("qty"),
            func.sum(it.cost_sold).label("cost"),
            func.sum(it.profit).label("profit"),
            func.count(distinct(it.product_name)).label("products"),
        )
        .where(it.order_id.in_(select(order_ids.c.id)), it.vendor_name.is_not(None))
        .group_by(it.vendor_name)
        .order_by(func.sum(it.line_total).desc().nulls_last())
    )
    if limit:
        stmt = stmt.limit(limit)
    rows = db.execute(stmt).all()
    total_sales = sum(_f(r.sales) for r in rows) or 1.0
    result = []
    for r in rows:
        sales = _f(r.sales)
        cust = _vendor_customers(db, f, r.vendor)
        completion = _vendor_completion(db, f, r.vendor)
        result.append({
            "vendor_name": r.vendor,
            "total_sales": round(sales, 2),
            "distinct_orders": r.orders or 0,
            "customers": cust,
            "quantity": round(_f(r.qty), 2),
            "total_cost": round(_f(r.cost), 2),
            "total_profit": round(_f(r.profit), 2),
            "profit_margin": round(_f(r.profit) / sales * 100, 2) if sales else 0.0,
            "product_count": r.products or 0,
            "average_order_value": round(sales / r.orders, 2) if r.orders else 0.0,
            "sales_share": round(sales / total_sales * 100, 2),
            "completion_rate": completion,
        })
    return result


def _vendor_customers(db: Session, f: AnalyticsFilter, vendor: str) -> int:
    order_ids = _order_id_subquery(db, f)
    return db.execute(
        select(func.count(distinct(Order.customer_key)))
        .select_from(Order)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(Order.id.in_(select(order_ids.c.id)), OrderItem.vendor_name == vendor)
    ).scalar() or 0


def _vendor_completion(db: Session, f: AnalyticsFilter, vendor: str) -> float:
    order_ids = _order_id_subquery(db, f)
    total, completed = db.execute(
        select(
            func.count(distinct(Order.id)),
            func.count(distinct(case((Order.order_status_normalized == _COMPLETED, Order.id)))),
        )
        .select_from(Order)
        .join(OrderItem, OrderItem.order_id == Order.id)
        .where(Order.id.in_(select(order_ids.c.id)), OrderItem.vendor_name == vendor)
    ).one()
    return round((completed or 0) / total * 100, 2) if total else 0.0


def products(db: Session, f: AnalyticsFilter, limit: int | None = None, order_by: str = "sales") -> list[dict]:
    order_ids = _order_id_subquery(db, f)
    it = OrderItem
    sort_col = {
        "sales": func.sum(it.line_total),
        "orders": func.count(distinct(it.order_id)),
        "qty": func.sum(it.qty),
        "profit": func.sum(it.profit),
    }.get(order_by, func.sum(it.line_total))

    stmt = (
        select(
            it.product_name.label("product"),
            func.max(it.product_id).label("product_id"),
            func.max(it.vendor_name).label("vendor"),
            func.sum(it.line_total).label("sales"),
            func.count(distinct(it.order_id)).label("orders"),
            func.sum(it.qty).label("qty"),
            func.sum(it.cost_sold).label("cost"),
            func.sum(it.profit).label("profit"),
            func.avg(it.unit_price).label("avg_price"),
        )
        .where(it.order_id.in_(select(order_ids.c.id)), it.product_name.is_not(None))
        .group_by(it.product_name)
        .order_by(sort_col.desc().nulls_last())
    )
    if limit:
        stmt = stmt.limit(limit)
    rows = db.execute(stmt).all()
    total_sales = sum(_f(r.sales) for r in rows) or 1.0
    return [
        {
            "product_name": r.product,
            "product_id": r.product_id,
            "vendor_name": r.vendor,
            "total_sales": round(_f(r.sales), 2),
            "distinct_orders": r.orders or 0,
            "quantity": round(_f(r.qty), 2),
            "average_price": round(_f(r.avg_price), 2),
            "total_cost": round(_f(r.cost), 2),
            "total_profit": round(_f(r.profit), 2),
            "profit_margin": round(_f(r.profit) / _f(r.sales) * 100, 2) if _f(r.sales) else 0.0,
            "sales_share": round(_f(r.sales) / total_sales * 100, 2),
        }
        for r in rows
    ]


# --------------------------------------------------------------------------- #
# Payment breakdowns (order-level, kept separate) — section 26
# --------------------------------------------------------------------------- #
def payments(db: Session, f: AnalyticsFilter, dimension: str = "payment_method") -> list[dict]:
    col = {
        "payment_method": Order.payment_method,
        "payment_type": Order.payment_type,
        "payment_brand": Order.payment_brand,
    }.get(dimension, Order.payment_method)

    base = apply_order_filters(select(Order), f, db).subquery()
    o = base.c
    dim = getattr(o, col.key)

    if dimension == "payment_brand":
        # Loyalty-points redemptions carry no card brand by design (app.utils.payment),
        # so an empty brand almost always means a points payment. Surface those as their
        # own POINT slice instead of the generic "غير متوفر", which stays reserved for a
        # genuinely missing brand on a non-points order (a flagged data-quality issue).
        dim = case(
            (
                and_(
                    or_(dim.is_(None), func.trim(dim) == ""),
                    loyalty_points_sql(o.payment_method),
                ),
                literal(LOYALTY_POINTS_LABEL),
            ),
            else_=dim,
        )

    rows = db.execute(
        select(
            dim.label("value"),
            func.sum(case((o.order_status_normalized == _COMPLETED, o.order_total), else_=0)).label("sales"),
            func.count(o.id).label("orders"),
            func.sum(o.profit).label("profit"),
            func.count(distinct(case((o.order_status_normalized == _COMPLETED, o.id)))).label("completed"),
            func.count(distinct(case((o.order_status_normalized.in_(DEFAULT_INCOMPLETE_STATUSES), o.id)))).label("incomplete"),
        ).select_from(base).group_by(dim).order_by(func.sum(o.order_total).desc().nulls_last())
    ).all()

    total_sales = sum(_f(r.sales) for r in rows) or 1.0
    return [
        {
            "value": r.value or NOT_AVAILABLE_AR,
            "total_sales": round(_f(r.sales), 2),
            "orders": r.orders or 0,
            "profit": round(_f(r.profit), 2),
            "share": round(_f(r.sales) / total_sales * 100, 2),
            "average_order_value": round(_f(r.sales) / r.completed, 2) if r.completed else 0.0,
            "completion_rate": round((r.completed or 0) / r.orders * 100, 2) if r.orders else 0.0,
            "incomplete_rate": round((r.incomplete or 0) / r.orders * 100, 2) if r.orders else 0.0,
        }
        for r in rows
    ]


# --------------------------------------------------------------------------- #
# Status distribution (section 20)
# --------------------------------------------------------------------------- #
def statuses(db: Session, f: AnalyticsFilter) -> list[dict]:
    base = apply_order_filters(select(Order), f, db).subquery()
    o = base.c
    rows = db.execute(
        select(
            o.order_status_normalized.label("status"),
            func.count(o.id).label("orders"),
            func.sum(o.order_total).label("value"),
        ).select_from(base).group_by(o.order_status_normalized)
    ).all()
    total = sum(r.orders for r in rows) or 1
    return [
        {
            "status": r.status,
            "orders": r.orders,
            "value": round(_f(r.value), 2),
            "share": round(r.orders / total * 100, 2),
        }
        for r in rows
    ]


# --------------------------------------------------------------------------- #
# Per-country purchasing breakdown (derived from the phone number) — section 12
# --------------------------------------------------------------------------- #
def _key_to_mobile(db: Session, f: AnalyticsFilter) -> dict[str, str | None]:
    """Map each ``customer_key`` to its normalized mobile within active imports."""
    rows = db.execute(
        select(Customer.customer_key, Customer.mobile_normalized)
        .where(Customer.import_id.in_(_active_import_ids(db, f.import_id)))
    ).all()
    out: dict[str, str | None] = {}
    for key, mobile in rows:
        # First non-null mobile wins for a key (keys can recur across imports).
        if key not in out or (out[key] is None and mobile):
            out[key] = mobile
    return out


def _keys_for_country(db: Session, f: AnalyticsFilter) -> list[str]:
    """Customer keys whose phone-derived country matches ``f.country_code``.

    Mirrors the attribution used by :func:`countries` (stored mobile first, then the
    key itself when it *is* a phone number) so slicing the dashboard by country is
    consistent with the per-country chart. Keys with no order presence are harmless.
    """
    key_to_mobile = _key_to_mobile(db, f)
    order_keys = db.execute(
        select(distinct(Order.customer_key)).where(
            Order.deleted_at.is_(None),
            Order.import_id.in_(_active_import_ids(db, f.import_id)),
            Order.customer_key.is_not(None),
        )
    ).scalars().all()
    matched: list[str] = []
    for key in order_keys:
        mobile = key_to_mobile.get(key) or (key if key and str(key).isdigit() else None)
        if country_from_phone(mobile).code == f.country_code:
            matched.append(key)
    return matched


def countries(db: Session, f: AnalyticsFilter) -> list[dict]:
    """Purchasing statistics per country, inferred from each customer's phone.

    Orders are aggregated per customer, every customer is attributed to a country
    via the calling code of its normalized mobile, then rolled up per country.
    Sales, profit and quantity honour the same completed-only / all-statuses scope
    as the summary KPIs so the figures stay coherent across the dashboard.
    """
    base = apply_order_filters(select(Order), f, db).where(
        Order.customer_key.is_not(None)
    ).subquery()
    o = base.c
    rows = db.execute(
        select(
            o.customer_key.label("key"),
            func.count(distinct(o.id)).label("orders"),
            func.count(distinct(case((o.order_status_normalized == _COMPLETED, o.id)))).label("completed_orders"),
            func.sum(case((o.order_status_normalized == _COMPLETED, o.order_total), else_=0)).label("sales_completed"),
            func.sum(o.order_total).label("sales_all"),
            func.sum(case((o.order_status_normalized == _COMPLETED, o.profit), else_=0)).label("profit_completed"),
            func.sum(o.profit).label("profit_all"),
            func.sum(o.total_qty).label("qty"),
        ).select_from(base).group_by(o.customer_key)
    ).all()

    key_to_mobile = _key_to_mobile(db, f)
    scope_completed = f.sales_status_scope == SalesStatusScope.COMPLETED_ONLY

    agg: dict[str, dict] = {}
    for r in rows:
        # Prefer the customer's stored mobile; fall back to the key itself when it
        # *is* a phone number (identity keys are prefixed id:/name:/user:).
        mobile = key_to_mobile.get(r.key) or (r.key if r.key and r.key.isdigit() else None)
        country = country_from_phone(mobile)
        bucket = agg.get(country.code)
        if bucket is None:
            bucket = {
                "country_code": country.code,
                "country_ar": country.name_ar,
                "country_en": country.name_en,
                "dial_code": country.dial_code,
                "flag": country.flag,
                "customers": 0,
                "distinct_orders": 0,
                "completed_orders": 0,
                "total_sales": 0.0,
                "total_profit": 0.0,
                "quantity": 0.0,
            }
            agg[country.code] = bucket
        bucket["customers"] += 1
        bucket["distinct_orders"] += r.orders or 0
        bucket["completed_orders"] += r.completed_orders or 0
        bucket["total_sales"] += _f(r.sales_completed) if scope_completed else _f(r.sales_all)
        bucket["total_profit"] += _f(r.profit_completed) if scope_completed else _f(r.profit_all)
        bucket["quantity"] += _f(r.qty)

    total_sales = sum(b["total_sales"] for b in agg.values()) or 1.0
    result = [
        {
            **b,
            "total_sales": round(b["total_sales"], 2),
            "total_profit": round(b["total_profit"], 2),
            "quantity": round(b["quantity"], 2),
            "average_order_value": round(b["total_sales"] / b["completed_orders"], 2) if b["completed_orders"] else 0.0,
            "profit_margin": round(b["total_profit"] / b["total_sales"] * 100, 2) if b["total_sales"] else 0.0,
            "sales_share": round(b["total_sales"] / total_sales * 100, 2),
        }
        for b in agg.values()
    ]
    result.sort(key=lambda x: x["total_sales"], reverse=True)
    return result


# --------------------------------------------------------------------------- #
# Previous-period comparison (section 22)
# --------------------------------------------------------------------------- #
def previous_period_filter(f: AnalyticsFilter) -> AnalyticsFilter | None:
    if not f.date_from or not f.date_to:
        return None
    span = f.date_to - f.date_from
    prev = f.model_copy()
    prev.date_to = f.date_from - timedelta(seconds=1)
    prev.date_from = f.date_from - span - timedelta(seconds=1)
    return prev


def growth(current: float, previous: float) -> dict:
    """Difference + growth %, guarding against divide-by-zero (section 21)."""
    diff = current - previous
    if previous == 0:
        pct = None  # avoid infinite growth; UI shows "جديد"/"غير متاح"
    else:
        pct = round(diff / previous * 100, 2)
    return {"current": round(current, 2), "previous": round(previous, 2),
            "difference": round(diff, 2), "growth_pct": pct}
