"""Orders listing (server-side pagination) + order detail drill-down (section 27)."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import NotFoundError
from app.models.data_quality import DataQualityIssue
from app.models.order import Order
from app.models.source_row import SourceRow
from app.schemas.filters import AnalyticsFilter
from app.services.analytics_service import _f, apply_order_filters

_SORTABLE = {
    "created_at": Order.created_at_parsed,
    "order_total": Order.order_total,
    "profit": Order.profit,
    "order_number": Order.order_number,
    "status": Order.order_status_normalized,
}


def list_orders(
    db: Session,
    f: AnalyticsFilter,
    search: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
    page: int = 1,
    page_size: int = 25,
) -> dict:
    stmt = apply_order_filters(select(Order), f, db)
    if search:
        like = f"%{search}%"
        stmt = stmt.where(
            Order.order_number.ilike(like) | Order.reference_number.ilike(like)
        )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0

    col = _SORTABLE.get(sort_by, Order.created_at_parsed)
    col = col.desc().nulls_last() if sort_dir == "desc" else col.asc().nulls_last()
    stmt = (
        stmt.options(selectinload(Order.items))
        .order_by(col)
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    orders = db.execute(stmt).scalars().all()

    return {
        "items": [_order_row(o) for o in orders],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
    }


def _order_row(o: Order) -> dict:
    return {
        "id": o.id,
        "order_number": o.order_number,
        "reference_number": o.reference_number,
        "created_at": o.created_at_parsed.isoformat() if o.created_at_parsed else None,
        "customer_key": o.customer_key,
        "vendors": sorted({i.vendor_name for i in o.items if i.vendor_name}),
        "products": sorted({i.product_name for i in o.items if i.product_name}),
        "item_count": o.item_count,
        "quantity": _f(o.total_qty),
        "order_total": _f(o.order_total),
        "total_cost": _f(o.total_cost),
        "profit": _f(o.profit),
        "status_original": o.order_status_original,
        "status_normalized": o.order_status_normalized,
        "payment_method": o.payment_method,
        "payment_type": o.payment_type,
        "payment_brand": o.payment_brand,
        "source_file": o.source_file,
    }


def order_detail(db: Session, order_id: int) -> dict:
    order = db.get(Order, order_id)
    if not order or order.deleted_at is not None:
        raise NotFoundError("لم يتم العثور على الطلب.", "Order not found.")

    items = db.execute(
        select(Order).where(Order.id == order_id).options(selectinload(Order.items))
    ).scalar_one().items

    source_row_ids = [i.source_row_id for i in items if i.source_row_id]
    source_rows = []
    if source_row_ids:
        source_rows = db.execute(
            select(SourceRow).where(SourceRow.id.in_(source_row_ids))
        ).scalars().all()

    issues = db.execute(
        select(DataQualityIssue).where(DataQualityIssue.order_id == order_id)
    ).scalars().all()

    return {
        "summary": _order_row(order),
        "calculation": {
            "total_source": order.total_source,
            "total_calculation_mode": order.total_calculation_mode,
            "cost_source": order.cost_source,
            "profit_source": order.profit_source,
            "calculation_warning": order.calculation_warning,
        },
        "status": {
            "original": order.order_status_original,
            "normalized": order.order_status_normalized,
        },
        "items": [
            {
                "product_id": i.product_id, "product_name": i.product_name,
                "brand_name": i.brand_name, "vendor_name": i.vendor_name,
                "unit_price": _f(i.unit_price), "cost_price": _f(i.cost_price),
                "qty": _f(i.qty), "line_total": _f(i.line_total),
                "cost_sold": _f(i.cost_sold), "profit": _f(i.profit),
                "excel_row_number": next(
                    (sr.excel_row_number for sr in source_rows if sr.id == i.source_row_id), None
                ),
            }
            for i in items
        ],
        "source_rows": [
            {"excel_row_number": sr.excel_row_number, "sheet_name": sr.sheet_name, "raw_data": sr.raw_data}
            for sr in source_rows
        ],
        "issues": [
            {
                "field_name": iss.field_name, "severity": iss.severity,
                "issue_type": iss.issue_type, "message_ar": iss.message_ar,
                "excel_row_number": iss.excel_row_number, "original_value": iss.original_value,
            }
            for iss in issues
        ],
    }
