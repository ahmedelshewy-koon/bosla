"""Security Alerts API (Phase 7, section 17)."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.audit_deps import (
    AuditContext,
    require_security_alerts_manage,
    require_security_alerts_read,
)
from app.core.exceptions import NotFoundError
from app.database.session import get_db
from app.models.security_alert import SecurityAlert
from app.models.user import User
from app.schemas.audit import SecurityAlertFilter, security_alert_filter_params
from app.schemas.common import ok
from app.services import security_alert_service
from app.services.audit_service import resolve_visible_scope

router = APIRouter()


def _alert_row(alert: SecurityAlert, actor: User | None) -> dict:
    return {
        "id": alert.id,
        "alert_type": alert.alert_type,
        "severity": alert.severity,
        "status": alert.status,
        "organization_id": alert.organization_id,
        "store_id": alert.store_id,
        "actor": {"id": actor.id, "name": actor.name, "email": actor.email} if actor else None,
        "related_audit_event_id": alert.related_audit_event_id,
        "title": alert.title,
        "description": alert.description,
        "metadata": alert.alert_metadata,
        "detected_at": alert.detected_at,
        "last_activity_at": alert.last_activity_at,
        "event_count": alert.event_count,
        "acknowledged_at": alert.acknowledged_at,
        "acknowledged_by_id": alert.acknowledged_by_id,
        "resolved_at": alert.resolved_at,
        "resolved_by_id": alert.resolved_by_id,
        "dismissed_at": alert.dismissed_at,
        "dismissed_by_id": alert.dismissed_by_id,
        "created_at": alert.created_at,
    }


def _scope_query(db: Session, context: AuditContext):
    org_ids, store_ids = resolve_visible_scope(db, context.scope)
    stmt = select(SecurityAlert)
    if not context.scope.is_global_admin:
        conditions = []
        if org_ids:
            conditions.append(SecurityAlert.organization_id.in_(org_ids))
        if store_ids:
            conditions.append(SecurityAlert.store_id.in_(store_ids))
        stmt = stmt.where(or_(*conditions)) if conditions else stmt.where(SecurityAlert.id.is_(None))
    return stmt


def _get_scoped_alert(db: Session, context: AuditContext, alert_id: int) -> SecurityAlert:
    stmt = _scope_query(db, context).where(SecurityAlert.id == alert_id)
    alert = db.execute(stmt).scalars().first()
    if alert is None:
        raise NotFoundError("التنبيه غير موجود.", "Security alert not found.")
    return alert


@router.get("")
def list_security_alerts(
    f: SecurityAlertFilter = Depends(security_alert_filter_params),
    context: AuditContext = Depends(require_security_alerts_read),
    db: Session = Depends(get_db),
):
    stmt = _scope_query(db, context)
    if f.status:
        stmt = stmt.where(SecurityAlert.status == f.status)
    if f.severity:
        stmt = stmt.where(SecurityAlert.severity == f.severity)
    if f.alert_type:
        stmt = stmt.where(SecurityAlert.alert_type == f.alert_type)
    if f.organization_id is not None:
        stmt = stmt.where(SecurityAlert.organization_id == f.organization_id)
    if f.store_id is not None:
        stmt = stmt.where(SecurityAlert.store_id == f.store_id)

    total = db.execute(select(func.count()).select_from(stmt.with_only_columns(SecurityAlert.id).subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(SecurityAlert.last_activity_at.desc())
        .offset((f.page - 1) * f.page_size).limit(f.page_size)
    ).scalars().all()
    actor_ids = [a.actor_user_id for a in rows if a.actor_user_id]
    actors = (
        {u.id: u for u in db.execute(select(User).where(User.id.in_(actor_ids))).scalars()}
        if actor_ids else {}
    )
    items = [_alert_row(a, actors.get(a.actor_user_id)) for a in rows]
    return ok({
        "items": items, "total": total, "page": f.page, "page_size": f.page_size,
        "pages": (total + f.page_size - 1) // f.page_size if f.page_size else 0,
    })


@router.get("/open-count")
def open_alert_count(
    context: AuditContext = Depends(require_security_alerts_read),
    db: Session = Depends(get_db),
):
    stmt = _scope_query(db, context).where(SecurityAlert.status == "open")
    count = db.execute(select(func.count()).select_from(stmt.with_only_columns(SecurityAlert.id).subquery())).scalar_one()
    return ok({"open_count": count})


@router.get("/{alert_id}")
def get_security_alert(
    alert_id: int,
    context: AuditContext = Depends(require_security_alerts_read),
    db: Session = Depends(get_db),
):
    alert = _get_scoped_alert(db, context, alert_id)
    actor = db.get(User, alert.actor_user_id) if alert.actor_user_id else None
    return ok(_alert_row(alert, actor))


@router.post("/{alert_id}/acknowledge")
def acknowledge_alert(
    alert_id: int,
    context: AuditContext = Depends(require_security_alerts_manage),
    db: Session = Depends(get_db),
):
    alert = _get_scoped_alert(db, context, alert_id)
    security_alert_service.acknowledge(db, alert, context.user)
    db.commit()
    return ok({"id": alert.id, "status": alert.status})


@router.post("/{alert_id}/resolve")
def resolve_alert(
    alert_id: int,
    context: AuditContext = Depends(require_security_alerts_manage),
    db: Session = Depends(get_db),
):
    alert = _get_scoped_alert(db, context, alert_id)
    security_alert_service.resolve(db, alert, context.user)
    db.commit()
    return ok({"id": alert.id, "status": alert.status})


@router.post("/{alert_id}/dismiss")
def dismiss_alert(
    alert_id: int,
    context: AuditContext = Depends(require_security_alerts_manage),
    db: Session = Depends(get_db),
):
    alert = _get_scoped_alert(db, context, alert_id)
    security_alert_service.dismiss(db, alert, context.user)
    db.commit()
    return ok({"id": alert.id, "status": alert.status})
