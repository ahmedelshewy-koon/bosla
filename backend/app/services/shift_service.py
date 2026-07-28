"""Shift analytics — brand totals for orders inside a daily time-of-day window
across a calendar date range (the analytics 'Employees' tab, section n/a).

This does not attribute orders to a specific employee (see
``0010_remove_employee_shift_analytics`` for why that was abandoned — no
reliable shift/attendance signal exists). Instead it lets whoever worked a
known shift (e.g. every day from 14:00 to 22:00 over a month) filter straight
to the orders placed in that window and see brand-level totals for
reconciliation.
"""

from __future__ import annotations

from datetime import datetime, time
from decimal import Decimal

from sqlalchemy import Select, and_, distinct, exists, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.models.customer import Customer
from app.models.imports import Import
from app.models.order import Order
from app.models.order_item import OrderItem
from app.schemas.shift import ShiftFilter

# The default full-day window the frontend applies when the manager hasn't
# narrowed the shift's time-of-day range — see _apply_shift_filters.
_FULL_DAY = (time(0, 0), time(23, 59))


def _f(value) -> float:
    if value is None:
        return 0.0
    if isinstance(value, Decimal):
        return float(value)
    return float(value)


def _active_import_ids(db: Session, filter_import_id: int | None) -> Select:
    stmt = select(Import.id).where(Import.deleted_at.is_(None))
    if filter_import_id:
        stmt = stmt.where(Import.id == filter_import_id)
    return stmt


def _time_str_expr(dialect: str):
    """Zero-padded 'HH:MM' of ``created_at_parsed``, portable across backends.

    Fixed-width zero-padded strings sort/compare lexicographically exactly
    like the times they represent, so the window check below can stay plain
    string comparison instead of per-dialect arithmetic.
    """
    col = Order.created_at_parsed
    if dialect == "postgresql":
        return func.to_char(col, "HH24:MI")
    return func.strftime("%H:%M", col)


def _apply_shift_filters(stmt: Select, f: ShiftFilter, db: Session) -> Select:
    dialect = db.bind.dialect.name
    range_start = datetime.combine(f.date_from, time.min)
    range_end = datetime.combine(f.date_to, time(23, 59, 59, 999999))

    conditions = [
        Order.deleted_at.is_(None),
        Order.import_id.in_(_active_import_ids(db, f.import_id)),
        Order.created_at_parsed >= range_start,
        Order.created_at_parsed <= range_end,
    ]

    # Only enforce a real time-of-day match when the caller actually narrowed
    # the daily window below the full 00:00-23:59 default. A full-day window
    # trivially contains every time-of-day, including the midnight default
    # backfilled onto date-only rows, so excluding those rows there would
    # just silently drop legitimate orders from day-level reports (e.g. "all
    # of this employee's orders this week") that don't care about time-of-day.
    if (f.time_from, f.time_to) != _FULL_DAY:
        t = _time_str_expr(dialect)
        tf, tt = f.time_from.strftime("%H:%M"), f.time_to.strftime("%H:%M")
        # Overnight shifts (e.g. 22:00 -> 06:00) wrap past midnight, so the
        # window is a union of "from end-of-day" and "from midnight to end"
        # instead of a single contiguous range.
        time_cond = and_(t >= tf, t <= tt) if tf <= tt else or_(t >= tf, t <= tt)
        # A date-only source row has no real time-of-day (defaulted to
        # midnight at parse time, see app.utils.dates) — including it here
        # would silently misattribute it to whichever narrow window covers
        # 00:00.
        conditions += [Order.has_valid_time.is_(True), time_cond]

    if f.brand_name:
        conditions.append(
            Order.id.in_(select(OrderItem.order_id).where(OrderItem.brand_name == f.brand_name))
        )
    if f.user_name:
        conditions.append(
            exists().where(
                Customer.import_id == Order.import_id,
                Customer.customer_key == Order.customer_key,
                Customer.user_name == f.user_name,
            )
        )
    return stmt.where(*conditions)


def brand_options(db: Session) -> list[str]:
    """Distinct product brand names available to filter the shift report by."""
    rows = db.execute(
        select(distinct(OrderItem.brand_name))
        .select_from(OrderItem)
        .join(Order, Order.id == OrderItem.order_id)
        .where(
            OrderItem.brand_name.is_not(None),
            Order.deleted_at.is_(None),
            Order.import_id.in_(_active_import_ids(db, None)),
        )
        .order_by(OrderItem.brand_name)
    ).scalars().all()
    return list(rows)


def employee_options(db: Session) -> list[str]:
    """Distinct ``user_name`` values (the sheet's account/buyer column,
    doubling here as employee identity — see ShiftFilter.user_name) that have
    placed at least one order."""
    rows = db.execute(
        select(distinct(Customer.user_name))
        .select_from(Customer)
        .where(
            Customer.user_name.is_not(None),
            Customer.import_id.in_(_active_import_ids(db, None)),
            exists().where(
                Order.import_id == Customer.import_id,
                Order.customer_key == Customer.customer_key,
                Order.deleted_at.is_(None),
            ),
        )
        .order_by(Customer.user_name)
    ).scalars().all()
    return list(rows)


def daily_breakdown(db: Session, f: ShiftFilter) -> list[dict]:
    """Per-day order/coin totals across the whole filtered range — the
    "report grouped by day" view for the Employees tab."""
    day_expr = func.date(Order.created_at_parsed)
    join_cond = OrderItem.order_id == Order.id
    if f.brand_name:
        join_cond = and_(join_cond, OrderItem.brand_name == f.brand_name)
    stmt = _apply_shift_filters(
        select(
            day_expr.label("day"),
            func.count(distinct(Order.id)).label("orders"),
            func.sum(OrderItem.coins_num).label("coins"),
        ).select_from(Order).outerjoin(OrderItem, join_cond),
        f, db,
    ).group_by(day_expr).order_by(day_expr)
    rows = db.execute(stmt).all()
    return [
        {"day": str(r.day), "total_orders": r.orders or 0, "total_coins": round(_f(r.coins), 2)}
        for r in rows
    ]


def brand_breakdown(db: Session, f: ShiftFilter) -> list[dict]:
    order_ids = _apply_shift_filters(select(Order.id), f, db).subquery()
    it = OrderItem
    conditions = [it.order_id.in_(select(order_ids.c.id)), it.brand_name.is_not(None)]
    if f.brand_name:
        conditions.append(it.brand_name == f.brand_name)
    rows = db.execute(
        select(
            it.brand_name.label("brand"),
            func.count(distinct(it.order_id)).label("orders"),
            func.sum(it.coins_num).label("coins"),
        )
        .where(*conditions)
        .group_by(it.brand_name)
        .order_by(func.sum(it.coins_num).desc().nulls_last())
    ).all()
    return [
        {
            "brand_name": r.brand,
            "total_orders": r.orders or 0,
            "total_coins": round(_f(r.coins), 2),
        }
        for r in rows
    ]


def listing(db: Session, f: ShiftFilter, page: int = 1, page_size: int = 25) -> dict:
    stmt = _apply_shift_filters(select(Order), f, db)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0

    stmt = (
        stmt.options(selectinload(Order.items))
        .order_by(Order.created_at_parsed.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    orders = db.execute(stmt).scalars().all()

    items = [
        {
            "id": o.id,
            "order_number": o.order_number,
            "created_at": o.created_at_parsed.isoformat() if o.created_at_parsed else None,
            "brands": sorted({i.brand_name for i in o.items if i.brand_name}),
            "total_coins": round(sum(_f(i.coins_num) for i in o.items), 2),
            "item_count": o.item_count,
            "order_total": _f(o.order_total),
            "status_normalized": o.order_status_normalized,
            "payment_brand": o.payment_brand,
        }
        for o in orders
    ]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
    }
