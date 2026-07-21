"""Data-quality dashboard: KPI cards, charts and issue listing (section 18)."""

from __future__ import annotations

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.constants import IssueType, Severity
from app.models.data_quality import DataQualityIssue as DQ
from app.models.imports import Import
from app.models.order import Order
from app.schemas.filters import AnalyticsFilter
from app.services.analytics_service import _active_import_ids, apply_order_filters


def _issue_base(db: Session, f: AnalyticsFilter):
    stmt = select(DQ).where(DQ.import_id.in_(_active_import_ids(db, f.import_id)))
    return stmt


def summary(db: Session, f: AnalyticsFilter) -> dict:
    import_ids = _active_import_ids(db, f.import_id)

    total_rows = db.execute(
        select(func.coalesce(func.sum(Import.row_count), 0)).where(
            Import.deleted_at.is_(None),
            Import.id.in_(import_ids) if f.import_id else Import.id.is_not(None),
        )
    ).scalar() or 0

    sev_counts = dict(
        db.execute(
            select(DQ.severity, func.count(DQ.id))
            .where(DQ.import_id.in_(import_ids))
            .group_by(DQ.severity)
        ).all()
    )
    total_issues = sum(sev_counts.values())

    invalid_dates = db.execute(
        select(func.count(DQ.id)).where(
            DQ.import_id.in_(import_ids), DQ.issue_type == IssueType.INVALID_DATE.value
        )
    ).scalar() or 0
    unknown_status = db.execute(
        select(func.count(DQ.id)).where(
            DQ.import_id.in_(import_ids), DQ.issue_type == IssueType.UNKNOWN_STATUS.value
        )
    ).scalar() or 0

    rows_with_issues = db.execute(
        select(func.count(func.distinct(DQ.source_row_id))).where(DQ.import_id.in_(import_ids))
    ).scalar() or 0

    duplicate_orders = db.execute(
        select(func.count()).select_from(
            select(Order.order_number, Order.import_id)
            .where(
                Order.deleted_at.is_(None),
                Order.import_id.in_(import_ids),
                Order.order_number.is_not(None),
            )
            .group_by(Order.order_number, Order.import_id)
            .having(func.count(Order.id) > 1)
            .subquery()
        )
    ).scalar() or 0

    return {
        "total_rows": total_rows,
        "valid_rows": max(total_rows - rows_with_issues, 0),
        "rows_with_issues": rows_with_issues,
        "critical": sev_counts.get(Severity.CRITICAL.value, 0),
        "high": sev_counts.get(Severity.HIGH.value, 0),
        "medium": sev_counts.get(Severity.MEDIUM.value, 0),
        "low": sev_counts.get(Severity.LOW.value, 0),
        "total_issues": total_issues,
        "missing_value_percentage": round(rows_with_issues / total_rows * 100, 2) if total_rows else 0.0,
        "duplicate_order_count": duplicate_orders,
        "invalid_date_count": invalid_dates,
        "unknown_status_count": unknown_status,
    }


def charts(db: Session, f: AnalyticsFilter) -> dict:
    import_ids = _active_import_ids(db, f.import_id)

    def group(col):
        return db.execute(
            select(col, func.count(DQ.id)).where(DQ.import_id.in_(import_ids)).group_by(col)
        ).all()

    by_field = [{"field": r[0] or "غير محدد", "count": r[1]} for r in group(DQ.field_name)]
    by_severity = [{"severity": r[0], "count": r[1]} for r in group(DQ.severity)]
    by_file = db.execute(
        select(Import.original_filename, func.count(DQ.id))
        .join(DQ, DQ.import_id == Import.id)
        .where(Import.deleted_at.is_(None))
        .group_by(Import.original_filename)
    ).all()

    return {
        "by_field": by_field,
        "by_severity": by_severity,
        "by_source_file": [{"file": r[0], "count": r[1]} for r in by_file],
    }


def issues(
    db: Session,
    f: AnalyticsFilter,
    severity: str | None = None,
    field_name: str | None = None,
    issue_type: str | None = None,
    search: str | None = None,
    only_unresolved: bool = False,
    page: int = 1,
    page_size: int = 50,
) -> dict:
    stmt = _issue_base(db, f)
    if severity:
        stmt = stmt.where(DQ.severity == severity)
    if field_name:
        stmt = stmt.where(DQ.field_name == field_name)
    if issue_type:
        stmt = stmt.where(DQ.issue_type == issue_type)
    if only_unresolved:
        stmt = stmt.where(DQ.is_resolved.is_(False))
    if search:
        stmt = stmt.where(DQ.order_number.ilike(f"%{search}%"))

    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0

    # Order by severity rank (CRITICAL first) then id.
    severity_rank = case(
        (DQ.severity == Severity.CRITICAL.value, 0),
        (DQ.severity == Severity.HIGH.value, 1),
        (DQ.severity == Severity.MEDIUM.value, 2),
        else_=3,
    )
    rows = db.execute(
        stmt.order_by(severity_rank, DQ.id).offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()

    # Resolve the order date for the linked orders in a single lookup.
    order_ids = {r.order_id for r in rows if r.order_id}
    date_map: dict[int, object] = {}
    if order_ids:
        date_map = dict(
            db.execute(
                select(Order.id, Order.created_at_parsed).where(Order.id.in_(order_ids))
            ).all()
        )

    def _order_date(order_id: int | None) -> str | None:
        dt = date_map.get(order_id) if order_id else None
        return dt.isoformat() if dt else None

    return {
        "items": [
            {
                "id": r.id,
                "severity": r.severity,
                "order_number": r.order_number,
                "order_date": _order_date(r.order_id),
                "reference_number": r.reference_number,
                "excel_row_number": r.excel_row_number,
                "field_name": r.field_name,
                "original_value": r.original_value,
                "issue_type": r.issue_type,
                "message_ar": r.message_ar,
                "message_en": r.message_en,
                "source_file": r.source_file,
                "sheet_name": r.sheet_name,
                "is_resolved": r.is_resolved,
                "resolution_note": r.resolution_note,
            }
            for r in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
    }
