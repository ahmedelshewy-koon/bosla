"""Excel + PDF Audit Trail reports (Phase 7, sections 21-22).

Both formats read from ``audit_service.export_events`` / ``get_summary`` —
the exact same scope/filter path as the list API — so exported rows always
match what the caller could see in the UI. Rows are captured *before* the
``data_exported`` audit event for this very export is recorded, so the
export never unintentionally includes itself.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.core.audit_taxonomy import (
    CATEGORY_LABELS_AR,
    CATEGORY_LABELS_EN,
    RESULT_LABELS_AR,
    RESULT_LABELS_EN,
    SEVERITY_LABELS_AR,
    SEVERITY_LABELS_EN,
    event_label,
)
from app.core.permissions import AuditPermission, AuditScope
from app.core.request_security import mask_ip
from app.models.user import User
from app.schemas.audit import AuditEventFilter
from app.services import audit_service
from app.services.excel_export_service import ExcelReport
from app.services.pdf_export_service import PdfReport

_HEADERS_AR = ["التاريخ والوقت", "الحدث", "رمز الحدث", "الفئة", "الشدة", "النتيجة",
               "الفاعل", "المستهدف", "المنظمة", "المتجر", "نوع الكيان", "رقم الكيان",
               "رقم الطلب", "عنوان IP", "الملخص"]


def _metadata_summary(metadata: dict | None) -> str:
    if not metadata:
        return ""
    parts = [f"{k}={v}" for k, v in list(metadata.items())[:3] if not isinstance(v, (dict, list))]
    return "، ".join(parts)


def _row(item: dict, *, can_view_ip: bool, locale: str) -> list[object]:
    labels = event_label(item["event_type"], locale)
    category_labels = CATEGORY_LABELS_AR if locale.startswith("ar") else CATEGORY_LABELS_EN
    severity_labels = SEVERITY_LABELS_AR if locale.startswith("ar") else SEVERITY_LABELS_EN
    result_labels = RESULT_LABELS_AR if locale.startswith("ar") else RESULT_LABELS_EN
    ip = item["ip_address"] if can_view_ip else mask_ip(item["ip_address"])
    return [
        item["created_at"].strftime("%Y-%m-%d %H:%M:%S") if item["created_at"] else "",
        labels,
        item["event_type"],
        category_labels.get(item["category"], item["category"] or ""),
        severity_labels.get(item["severity"], item["severity"]),
        result_labels.get(item["result"], item["result"] or ""),
        (item["actor"] or {}).get("name", ""),
        (item["target"] or {}).get("name", ""),
        (item["organization"] or {}).get("name", ""),
        (item["store"] or {}).get("name", ""),
        item["entity_type"] or "",
        item["entity_id"] if item["entity_id"] is not None else "",
        item["request_id"] or "",
        ip or "",
        _metadata_summary(item.get("metadata")),
    ]


def _applied_filters_dict(f: AuditEventFilter, *, user: User, scope_label: str) -> dict[str, object]:
    return {
        "date_from": f.date_from.isoformat() if f.date_from else "—",
        "date_to": f.date_to.isoformat() if f.date_to else "—",
        "organization_id": f.organization_id or "—",
        "store_id": f.store_id or "—",
        "actor_user_id": f.actor_user_id or "—",
        "event_type": f.event_type or "—",
        "severity": f.severity or "—",
        "result": f.result or "—",
        "search": f.search or "—",
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
        "generated_by": f"{user.name} ({user.email})",
        "authorization_scope": scope_label,
    }


def _scope_label(scope: AuditScope) -> str:
    if scope.is_global_admin:
        return "Global Admin — all organizations and stores"
    parts = []
    if scope.organization_ids:
        parts.append(f"organizations: {sorted(scope.organization_ids)}")
    if scope.store_ids:
        parts.append(f"stores: {sorted(scope.store_ids)}")
    return "; ".join(parts) or "none"


def build_excel(
    db: Session, *, user: User, scope: AuditScope, permissions: frozenset[AuditPermission],
    f: AuditEventFilter, locale: str = "ar",
) -> tuple[bytes, str, str]:
    items = audit_service.export_events(db, scope, f)
    can_view_ip = AuditPermission.VIEW_SENSITIVE_CONTEXT in permissions

    report = ExcelReport(title="سجل التدقيق — بوصلة" if locale.startswith("ar") else "Audit Trail — Bosla")
    rows = [_row(item, can_view_ip=can_view_ip, locale=locale) for item in items]
    report.add_table_sheet("Audit Events", _HEADERS_AR, rows, totals_row=False)

    summary = audit_service.get_summary(db, scope, f)
    kpis = {
        "total": ("إجمالي الأحداث", summary["total_events"]),
        "critical": ("أحداث حرجة", summary["critical_events"]),
        "blocked": ("إجراءات محظورة", summary["blocked_actions"]),
        "failed_logins": ("محاولات دخول فاشلة", summary["failed_logins"]),
        "permission_changes": ("تغييرات الصلاحيات", summary["permission_changes"]),
        "exports": ("عمليات تصدير", summary["data_exports"]),
        "admin_access": ("دخول إداري للمتاجر", summary["admin_store_access"]),
    }
    report.add_summary_sheet(kpis)
    if summary["top_event_types"]:
        report.add_table_sheet(
            "Events by Type", ["نوع الحدث", "العدد"],
            [[r["event_type"], r["count"]] for r in summary["top_event_types"]],
            number_columns={1},
        )
    if summary["daily_trend"]:
        report.add_table_sheet(
            "Daily Trend", ["اليوم", "عدد الأحداث"],
            [[r["day"], r["count"]] for r in summary["daily_trend"]],
            number_columns={1},
        )

    filters_dict = _applied_filters_dict(f, user=user, scope_label=_scope_label(scope))
    report.add_table_sheet(
        "Applied Filters", ["الحقل", "القيمة"],
        [[k, v] for k, v in filters_dict.items()], totals_row=False,
    )

    content = report.finish()
    filename = f"audit-trail-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.xlsx"
    return content, filename, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def build_pdf(
    db: Session, *, user: User, scope: AuditScope, permissions: frozenset[AuditPermission],
    f: AuditEventFilter, locale: str = "ar",
) -> tuple[bytes, str, str]:
    items = audit_service.export_events(db, scope, f)
    summary = audit_service.get_summary(db, scope, f)

    title = "تقرير سجل التدقيق" if locale.startswith("ar") else "Audit Trail Report"
    filters_dict = _applied_filters_dict(f, user=user, scope_label=_scope_label(scope))
    report = PdfReport(title=title, filters={
        "الفترة" if locale.startswith("ar") else "Period": f"{filters_dict['date_from']} → {filters_dict['date_to']}",
        "النطاق" if locale.startswith("ar") else "Scope": filters_dict["authorization_scope"],
    })
    report.add_kpi_cards([
        ("إجمالي الأحداث", str(summary["total_events"])),
        ("أحداث حرجة", str(summary["critical_events"])),
        ("إجراءات محظورة", str(summary["blocked_actions"])),
        ("محاولات دخول فاشلة", str(summary["failed_logins"])),
        ("تغييرات الصلاحيات", str(summary["permission_changes"])),
        ("عمليات تصدير", str(summary["data_exports"])),
    ])

    headers = ["الوقت", "الحدث", "الشدة", "النتيجة", "الفاعل", "المتجر"]
    table_rows = []
    for item in items[:200]:  # Bounded, readable pagination — not a raw metadata dump.
        table_rows.append([
            item["created_at"].strftime("%Y-%m-%d %H:%M") if item["created_at"] else "",
            event_label(item["event_type"], locale),
            SEVERITY_LABELS_AR.get(item["severity"], item["severity"]),
            RESULT_LABELS_AR.get(item["result"], item["result"] or "—"),
            (item["actor"] or {}).get("name", "—"),
            (item["store"] or {}).get("name", "—"),
        ])
    report.add_table("الأحداث" if locale.startswith("ar") else "Events", headers, table_rows)

    content = report.finish()
    filename = f"audit-trail-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}.pdf"
    return content, filename, "application/pdf"
