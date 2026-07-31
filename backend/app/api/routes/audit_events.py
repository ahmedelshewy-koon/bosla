"""Audit Trail API (Phase 7, section 9): list, detail, summary, export.

Authorization scope is always resolved server-side from ``AuditContext`` —
query params may only narrow it (``app.services.audit_service`` enforces
this), never broaden it. IP addresses are masked unless the caller holds
``audit.view_sensitive_context`` (Global Admin only).
"""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.audit_deps import AuditContext, get_audit_context, require_audit_export
from app.core.audit_taxonomy import AuditEventType, AuditResult
from app.core.exceptions import NotFoundError
from app.core.permissions import AuditPermission
from app.core.rate_limit import user_rate_limit
from app.core.request_security import mask_ip
from app.database.session import get_db
from app.schemas.audit import (
    AuditEventFilter,
    audit_event_filter_params,
)
from app.schemas.common import ok
from app.services import audit_export_service, audit_service
from app.services.audit_service import AuditService

router = APIRouter()
_export_rate_limit = Depends(user_rate_limit("audit_export", "RATE_LIMIT_EXPORT_PER_MINUTE"))


def _mask_item_ip(item: dict, context: AuditContext) -> dict:
    if not context.can(AuditPermission.VIEW_SENSITIVE_CONTEXT):
        item = {**item, "ip_address": mask_ip(item.get("ip_address"))}
    return item


@router.get("")
def list_audit_events(
    f: AuditEventFilter = Depends(audit_event_filter_params),
    context: AuditContext = Depends(get_audit_context),
    db: Session = Depends(get_db),
):
    items, total = audit_service.list_events(db, context.scope, f)
    items = [_mask_item_ip(item, context) for item in items]
    return ok({
        "items": items, "total": total, "page": f.page, "page_size": f.page_size,
        "pages": (total + f.page_size - 1) // f.page_size if f.page_size else 0,
    })


@router.get("/summary")
def audit_summary(
    f: AuditEventFilter = Depends(audit_event_filter_params),
    context: AuditContext = Depends(get_audit_context),
    db: Session = Depends(get_db),
):
    return ok(audit_service.get_summary(db, context.scope, f))


@router.get("/export.xlsx")
def export_excel(
    f: AuditEventFilter = Depends(audit_event_filter_params),
    context: AuditContext = Depends(require_audit_export),
    db: Session = Depends(get_db),
    _rate_limit: None = _export_rate_limit,
):
    content, filename, media_type = audit_export_service.build_excel(
        db, user=context.user, scope=context.scope, permissions=context.permissions, f=f,
    )
    AuditService.record(
        db, event_type=AuditEventType.DATA_EXPORTED.value, actor_id=context.user.id,
        organization_id=f.organization_id, store_id=f.store_id,
        entity_type="audit_export", result=AuditResult.SUCCESS,
        metadata={"format": "xlsx", "filters": f.model_dump(exclude_none=True, mode="json")},
    )
    db.commit()
    return Response(
        content=content, media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("/export.pdf")
def export_pdf(
    f: AuditEventFilter = Depends(audit_event_filter_params),
    context: AuditContext = Depends(require_audit_export),
    db: Session = Depends(get_db),
    _rate_limit: None = _export_rate_limit,
):
    content, filename, media_type = audit_export_service.build_pdf(
        db, user=context.user, scope=context.scope, permissions=context.permissions, f=f,
    )
    AuditService.record(
        db, event_type=AuditEventType.DATA_EXPORTED.value, actor_id=context.user.id,
        organization_id=f.organization_id, store_id=f.store_id,
        entity_type="audit_export", result=AuditResult.SUCCESS,
        metadata={"format": "pdf", "filters": f.model_dump(exclude_none=True, mode="json")},
    )
    db.commit()
    return Response(
        content=content, media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("/{event_id}")
def get_audit_event(
    event_id: int,
    context: AuditContext = Depends(get_audit_context),
    db: Session = Depends(get_db),
):
    detail = audit_service.get_event_detail(db, context.scope, event_id)
    if detail is None:
        raise NotFoundError("الحدث غير موجود.", "Audit event not found.")
    if not context.can(AuditPermission.VIEW_SENSITIVE_CONTEXT):
        detail = {**detail, "ip_address": mask_ip(detail.get("ip_address"))}
    return ok(detail)
