"""Audit Trail & Security Alerts request/response shapes (Phase 7, section 9)."""

from __future__ import annotations

from datetime import datetime

from fastapi import Query
from pydantic import BaseModel, model_validator

MAX_PAGE_SIZE = 100
MAX_DATE_RANGE_DAYS = 366

SORTABLE_FIELDS = {"created_at", "severity", "result", "event_type", "category"}


class AuditEventFilter(BaseModel):
    date_from: datetime | None = None
    date_to: datetime | None = None
    event_type: str | None = None
    category: str | None = None
    severity: str | None = None
    result: str | None = None
    actor_user_id: int | None = None
    target_user_id: int | None = None
    organization_id: int | None = None
    store_id: int | None = None
    entity_type: str | None = None
    entity_id: int | None = None
    request_id: str | None = None
    search: str | None = None
    page: int = 1
    page_size: int = 25
    sort_by: str = "created_at"
    sort_order: str = "desc"

    @model_validator(mode="after")
    def _validate(self) -> "AuditEventFilter":
        from app.core.exceptions import ValidationAppError

        if self.page < 1:
            raise ValidationAppError("رقم الصفحة غير صالح.", "Invalid page number.")
        if self.page_size < 1 or self.page_size > MAX_PAGE_SIZE:
            raise ValidationAppError(
                "حجم الصفحة غير صالح.", f"page_size must be between 1 and {MAX_PAGE_SIZE}.",
            )
        if self.sort_by not in SORTABLE_FIELDS:
            raise ValidationAppError(
                "حقل الترتيب غير مدعوم.", f"sort_by must be one of {sorted(SORTABLE_FIELDS)}.",
            )
        if self.sort_order not in ("asc", "desc"):
            raise ValidationAppError("اتجاه الترتيب غير صالح.", "sort_order must be 'asc' or 'desc'.")
        if self.date_from and self.date_to:
            if self.date_to < self.date_from:
                raise ValidationAppError("النطاق الزمني غير صالح.", "date_to must be after date_from.")
            if (self.date_to - self.date_from).days > MAX_DATE_RANGE_DAYS:
                raise ValidationAppError(
                    "النطاق الزمني كبير جدًا.",
                    f"Date range cannot exceed {MAX_DATE_RANGE_DAYS} days.",
                )
        return self


def audit_event_filter_params(
    date_from: datetime | None = Query(None),
    date_to: datetime | None = Query(None),
    event_type: str | None = Query(None),
    category: str | None = Query(None),
    severity: str | None = Query(None),
    result: str | None = Query(None),
    actor_user_id: int | None = Query(None),
    target_user_id: int | None = Query(None),
    organization_id: int | None = Query(None),
    store_id: int | None = Query(None),
    entity_type: str | None = Query(None),
    entity_id: int | None = Query(None),
    request_id: str | None = Query(None),
    search: str | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=MAX_PAGE_SIZE),
    sort_by: str = Query("created_at"),
    sort_order: str = Query("desc"),
) -> AuditEventFilter:
    return AuditEventFilter(
        date_from=date_from, date_to=date_to, event_type=event_type, category=category,
        severity=severity, result=result, actor_user_id=actor_user_id,
        target_user_id=target_user_id, organization_id=organization_id, store_id=store_id,
        entity_type=entity_type, entity_id=entity_id, request_id=request_id, search=search,
        page=page, page_size=page_size, sort_by=sort_by, sort_order=sort_order,
    )


class SecurityAlertFilter(BaseModel):
    status: str | None = None
    severity: str | None = None
    alert_type: str | None = None
    organization_id: int | None = None
    store_id: int | None = None
    page: int = 1
    page_size: int = 25

    @model_validator(mode="after")
    def _validate(self) -> "SecurityAlertFilter":
        from app.core.exceptions import ValidationAppError

        if self.page < 1:
            raise ValidationAppError("رقم الصفحة غير صالح.", "Invalid page number.")
        if self.page_size < 1 or self.page_size > MAX_PAGE_SIZE:
            raise ValidationAppError(
                "حجم الصفحة غير صالح.", f"page_size must be between 1 and {MAX_PAGE_SIZE}.",
            )
        return self


def security_alert_filter_params(
    status: str | None = Query(None),
    severity: str | None = Query(None),
    alert_type: str | None = Query(None),
    organization_id: int | None = Query(None),
    store_id: int | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=MAX_PAGE_SIZE),
) -> SecurityAlertFilter:
    return SecurityAlertFilter(
        status=status, severity=severity, alert_type=alert_type,
        organization_id=organization_id, store_id=store_id, page=page, page_size=page_size,
    )
