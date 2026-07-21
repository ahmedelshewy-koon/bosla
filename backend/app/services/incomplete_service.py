"""Incomplete-orders analytics + listing (section 16)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.constants import (
    DEFAULT_INCOMPLETE_STATUSES,
    OPTIONAL_INCOMPLETE_STATUSES,
    OrderStatus,
)
from app.models.order import Order
from app.schemas.filters import AnalyticsFilter
from app.services.analytics_service import _f, apply_order_filters

RIYADH_TZ = timezone(timedelta(hours=3))


def _now() -> datetime:
    # Naive Riyadh wall-clock. Parsed source dates are stored naive, so keeping
    # "now" naive lets age subtraction/comparison work across DB backends.
    return datetime.now(RIYADH_TZ).replace(tzinfo=None)


def incomplete_statuses(include_cancelled: bool, include_refunded: bool) -> set[str]:
    statuses = set(DEFAULT_INCOMPLETE_STATUSES)
    if include_cancelled:
        statuses.add(OrderStatus.CANCELLED.value)
    if include_refunded:
        statuses.add(OrderStatus.REFUNDED.value)
    return statuses


def _base(db: Session, f: AnalyticsFilter, statuses: set[str]):
    return apply_order_filters(select(Order), f, db).where(
        Order.order_status_normalized.in_(statuses)
    )


def summary(db: Session, f: AnalyticsFilter, include_cancelled=False, include_refunded=False) -> dict:
    statuses = incomplete_statuses(include_cancelled, include_refunded)
    base = _base(db, f, statuses).subquery()
    o = base.c
    now = _now()
    d1 = now - timedelta(hours=24)
    d2 = now - timedelta(hours=48)
    d7 = now - timedelta(days=7)

    # Average age in seconds — portable across Postgres (extract epoch) and SQLite (julianday).
    if db.bind.dialect.name == "postgresql":
        age_seconds = func.avg(func.extract("epoch", now - o.created_at_parsed))
    else:
        age_seconds = func.avg((func.julianday("now") - func.julianday(o.created_at_parsed)) * 86400)

    row = db.execute(
        select(
            func.count(o.id),
            func.sum(o.order_total),
            func.min(o.created_at_parsed),
            age_seconds,
        ).select_from(base)
    ).one()

    def status_count(status: str) -> int:
        return db.execute(
            select(func.count(o.id)).select_from(base).where(o.order_status_normalized == status)
        ).scalar() or 0

    def older_than(ts) -> int:
        return db.execute(
            select(func.count(o.id)).select_from(base).where(o.created_at_parsed < ts)
        ).scalar() or 0

    avg_seconds = row[3] or 0
    return {
        "incomplete_count": row[0] or 0,
        "incomplete_value": round(_f(row[1]), 2),
        "pending_count": status_count(OrderStatus.PENDING.value),
        "processing_count": status_count(OrderStatus.PROCESSING.value),
        "failed_count": status_count(OrderStatus.FAILED.value),
        "unknown_count": status_count(OrderStatus.UNKNOWN.value),
        "cancelled_count": status_count(OrderStatus.CANCELLED.value),
        "refunded_count": status_count(OrderStatus.REFUNDED.value),
        "oldest_order_at": row[2].isoformat() if row[2] else None,
        "average_age_hours": round(avg_seconds / 3600, 1) if avg_seconds else 0.0,
        "older_than_24h": older_than(d1),
        "older_than_48h": older_than(d2),
        "older_than_7d": older_than(d7),
    }


def listing(
    db: Session,
    f: AnalyticsFilter,
    include_cancelled=False,
    include_refunded=False,
    search: str | None = None,
    min_age_hours: int | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict:
    statuses = incomplete_statuses(include_cancelled, include_refunded)
    stmt = _base(db, f, statuses)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(
            (Order.order_number.ilike(like)) | (Order.reference_number.ilike(like))
        )
    if min_age_hours:
        cutoff = _now() - timedelta(hours=min_age_hours)
        stmt = stmt.where(Order.created_at_parsed < cutoff)

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0
    stmt = (
        stmt.options(selectinload(Order.items))
        .order_by(Order.created_at_parsed.asc().nulls_last())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    orders = db.execute(stmt).scalars().all()
    now = _now()

    items = []
    for order in orders:
        age = None
        if order.created_at_parsed:
            delta = now - order.created_at_parsed
            age = round(delta.total_seconds() / 3600, 1)
        items.append({
            "id": order.id,
            "order_number": order.order_number,
            "reference_number": order.reference_number,
            "created_at": order.created_at_parsed.isoformat() if order.created_at_parsed else None,
            "age_hours": age,
            "customer_key": order.customer_key,
            "vendors": sorted({i.vendor_name for i in order.items if i.vendor_name}),
            "products": sorted({i.product_name for i in order.items if i.product_name}),
            "order_total": _f(order.order_total),
            "status_original": order.order_status_original,
            "status_normalized": order.order_status_normalized,
            "payment_method": order.payment_method,
            "payment_type": order.payment_type,
            "payment_brand": order.payment_brand,
            "source_file": order.source_file,
            "source_sheet": order.source_sheet,
        })

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
    }
