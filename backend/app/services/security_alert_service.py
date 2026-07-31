"""Deterministic security detection rules + Security Alert lifecycle
(Phase 7, sections 15-17). No ML, no external SIEM — fixed thresholds over a
rolling window, evaluated synchronously right after each audit event is
recorded (see ``AuditService.record``).

Deduplication policy (documented per section 16): alerts of the same
``(alert_type, actor_user_id, organization_id, store_id)`` are aggregated —
a matching still-open alert with recent activity has its ``event_count``
incremented and ``last_activity_at`` bumped instead of spawning a duplicate.
The aggregation window is ``DEDUP_WINDOW_MINUTES``; once an alert falls
outside that window (or is resolved/dismissed), the next matching event
starts a fresh one.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit_taxonomy import AuditEventType, AuditResult, AuditSeverity
from app.core.exceptions import ValidationAppError
from app.core.metadata_sanitizer import sanitize_metadata
from app.models.audit_log import AuditLog
from app.models.security_alert import SecurityAlert, SecurityAlertStatus
from app.models.user import User

DEDUP_WINDOW_MINUTES = 60

FAILED_LOGIN_BURST_THRESHOLD = 5
FAILED_LOGIN_BURST_WINDOW_MINUTES = 15

PERMISSION_DENIAL_BURST_THRESHOLD = 5
PERMISSION_DENIAL_BURST_WINDOW_MINUTES = 15

INVITATION_ABUSE_THRESHOLD = 3
INVITATION_ABUSE_WINDOW_MINUTES = 30

EXPORT_BURST_THRESHOLD = 10
EXPORT_BURST_WINDOW_MINUTES = 15

_SENSITIVE_ROLE_CHANGE_EVENTS = frozenset({
    AuditEventType.MEMBERSHIP_ROLE_CHANGED, AuditEventType.STORE_MEMBERSHIP_ROLE_CHANGED,
    AuditEventType.MEMBERSHIP_DEACTIVATED, AuditEventType.STORE_MEMBERSHIP_DEACTIVATED,
    AuditEventType.USER_DEACTIVATED,
})


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _count_recent(db: Session, *, action: str, window_minutes: int,
                  ip_address: str | None = None, actor_user_id: int | None = None) -> int:
    cutoff = _now() - timedelta(minutes=window_minutes)
    stmt = select(func.count()).select_from(AuditLog).where(
        AuditLog.action == action, AuditLog.created_at >= cutoff,
    )
    if ip_address is not None:
        stmt = stmt.where(AuditLog.ip_address == ip_address)
    if actor_user_id is not None:
        stmt = stmt.where(AuditLog.user_id == actor_user_id)
    return db.execute(stmt).scalar_one()


def _upsert_alert(
    db: Session, *,
    alert_type: str, severity: AuditSeverity, title: str, description: str,
    organization_id: int | None, store_id: int | None, actor_user_id: int | None,
    related_event: AuditLog, metadata: dict | None = None,
) -> SecurityAlert:
    cutoff = _now() - timedelta(minutes=DEDUP_WINDOW_MINUTES)
    existing = db.execute(
        select(SecurityAlert).where(
            SecurityAlert.alert_type == alert_type,
            SecurityAlert.actor_user_id == actor_user_id,
            SecurityAlert.organization_id == organization_id,
            SecurityAlert.store_id == store_id,
            SecurityAlert.status.in_([SecurityAlertStatus.OPEN.value, SecurityAlertStatus.ACKNOWLEDGED.value]),
            SecurityAlert.last_activity_at >= cutoff,
        ).order_by(SecurityAlert.last_activity_at.desc())
    ).scalars().first()

    if existing is not None:
        existing.event_count += 1
        existing.last_activity_at = _now()
        existing.related_audit_event_id = related_event.id
        return existing

    alert = SecurityAlert(
        alert_type=alert_type,
        severity=severity.value,
        status=SecurityAlertStatus.OPEN.value,
        organization_id=organization_id,
        store_id=store_id,
        actor_user_id=actor_user_id,
        related_audit_event_id=related_event.id,
        title=title,
        description=description,
        alert_metadata=sanitize_metadata(metadata),
        detected_at=_now(),
        last_activity_at=_now(),
        event_count=1,
    )
    db.add(alert)
    # Autoflush is off project-wide — flush so a second detection rule firing
    # later in the *same* request (e.g. a bulk operation emitting several
    # sensitive-change events) sees this alert on its own dedup lookup above,
    # instead of racing to create a duplicate.
    db.flush()
    return alert


def evaluate(db: Session, event: AuditLog) -> None:
    """Dispatch an audit event to whichever detection rules apply."""
    action = event.action
    if action == AuditEventType.LOGIN_FAILED.value:
        _check_failed_login_burst(db, event)
    elif action in (AuditEventType.PERMISSION_DENIED.value, AuditEventType.CROSS_SCOPE_ACCESS_BLOCKED.value):
        _check_permission_denial_burst(db, event)
    elif action == AuditEventType.INVITATION_ACCEPTED.value and event.result != AuditResult.SUCCESS.value:
        _check_invitation_abuse(db, event)
    elif action == AuditEventType.INVITATION_RESENT.value:
        _check_invitation_resend_abuse(db, event)
    elif action in _SENSITIVE_ROLE_CHANGE_EVENTS:
        _check_sensitive_permission_change(db, event)
    elif action == AuditEventType.ADMIN_STORE_ACCESS.value:
        _check_admin_store_access(db, event)
    elif action == AuditEventType.DATA_EXPORTED.value:
        _check_export_activity(db, event)


def _check_failed_login_burst(db: Session, event: AuditLog) -> None:
    if not event.ip_address:
        return
    count = _count_recent(
        db, action=AuditEventType.LOGIN_FAILED.value,
        window_minutes=FAILED_LOGIN_BURST_WINDOW_MINUTES, ip_address=event.ip_address,
    )
    if count < FAILED_LOGIN_BURST_THRESHOLD:
        return
    # Never expose which email(s) were attempted — count + source only.
    _upsert_alert(
        db, alert_type="failed_login_burst", severity=AuditSeverity.CRITICAL,
        title="Repeated failed login attempts",
        description=f"{count} failed login attempts from the same source within "
                    f"{FAILED_LOGIN_BURST_WINDOW_MINUTES} minutes.",
        organization_id=None, store_id=None, actor_user_id=None,
        related_event=event, metadata={"ip_hint": event.ip_address, "window_minutes": FAILED_LOGIN_BURST_WINDOW_MINUTES},
    )


def _check_permission_denial_burst(db: Session, event: AuditLog) -> None:
    if event.user_id is None:
        return
    count = (
        _count_recent(db, action=AuditEventType.PERMISSION_DENIED.value,
                       window_minutes=PERMISSION_DENIAL_BURST_WINDOW_MINUTES, actor_user_id=event.user_id)
        + _count_recent(db, action=AuditEventType.CROSS_SCOPE_ACCESS_BLOCKED.value,
                        window_minutes=PERMISSION_DENIAL_BURST_WINDOW_MINUTES, actor_user_id=event.user_id)
    )
    if count < PERMISSION_DENIAL_BURST_THRESHOLD:
        return
    _upsert_alert(
        db, alert_type="repeated_permission_denials", severity=AuditSeverity.WARNING,
        title="Repeated unauthorized access attempts",
        description=f"{count} blocked/denied access attempts by the same user within "
                    f"{PERMISSION_DENIAL_BURST_WINDOW_MINUTES} minutes.",
        organization_id=event.organization_id, store_id=event.store_id, actor_user_id=event.user_id,
        related_event=event,
    )


def _check_invitation_abuse(db: Session, event: AuditLog) -> None:
    reason = (event.audit_metadata or {}).get("reason", "unknown")
    target_user_id = event.target_user_id
    cutoff = _now() - timedelta(minutes=INVITATION_ABUSE_WINDOW_MINUTES)
    stmt = select(func.count()).select_from(AuditLog).where(
        AuditLog.action == AuditEventType.INVITATION_ACCEPTED.value,
        AuditLog.result != AuditResult.SUCCESS.value,
        AuditLog.created_at >= cutoff,
    )
    if target_user_id:
        # A specific invitation's token is being retried (expired/cancelled/
        # superseded/already-accepted) — key by the invited user.
        stmt = stmt.where(AuditLog.target_user_id == target_user_id)
    elif event.ip_address:
        # No invitation matched at all (malformed/guessed token) — nothing to
        # key by except the source, same as the failed-login rule.
        stmt = stmt.where(AuditLog.target_user_id.is_(None), AuditLog.ip_address == event.ip_address)
    else:
        return
    count = db.execute(stmt).scalar_one()
    if count < INVITATION_ABUSE_THRESHOLD:
        return
    _upsert_alert(
        db, alert_type="invitation_abuse", severity=AuditSeverity.WARNING,
        title="Repeated invalid invitation attempts",
        description=f"{count} invalid/expired/replayed invitation attempts within "
                    f"{INVITATION_ABUSE_WINDOW_MINUTES} minutes (reason: {reason}).",
        organization_id=event.organization_id, store_id=None, actor_user_id=target_user_id,
        related_event=event, metadata={"reason": reason},
    )


def _check_invitation_resend_abuse(db: Session, event: AuditLog) -> None:
    if event.user_id is None:
        return
    count = _count_recent(
        db, action=AuditEventType.INVITATION_RESENT.value,
        window_minutes=INVITATION_ABUSE_WINDOW_MINUTES, actor_user_id=event.user_id,
    )
    if count < INVITATION_ABUSE_THRESHOLD:
        return
    _upsert_alert(
        db, alert_type="invitation_abuse", severity=AuditSeverity.WARNING,
        title="Excessive invitation resend attempts",
        description=f"{count} invitation resends by the same actor within "
                    f"{INVITATION_ABUSE_WINDOW_MINUTES} minutes.",
        organization_id=event.organization_id, store_id=None, actor_user_id=event.user_id,
        related_event=event,
    )


def _check_sensitive_permission_change(db: Session, event: AuditLog) -> None:
    if event.result != AuditResult.SUCCESS.value:
        return
    _upsert_alert(
        db, alert_type="sensitive_permission_change", severity=AuditSeverity.CRITICAL,
        title="Sensitive permission change",
        description=f"'{event.action}' affecting user #{event.target_user_id}.",
        organization_id=event.organization_id, store_id=event.store_id, actor_user_id=event.user_id,
        related_event=event, metadata={"target_user_id": event.target_user_id},
    )


def _check_admin_store_access(db: Session, event: AuditLog) -> None:
    _upsert_alert(
        db, alert_type="admin_store_access", severity=AuditSeverity.WARNING,
        title="Global Admin accessed a store directly",
        description=f"Global Admin accessed store #{event.store_id} outside their own membership.",
        organization_id=event.organization_id, store_id=event.store_id, actor_user_id=event.user_id,
        related_event=event,
    )


def _check_export_activity(db: Session, event: AuditLog) -> None:
    if event.user_id is None:
        return
    count = _count_recent(
        db, action=AuditEventType.DATA_EXPORTED.value,
        window_minutes=EXPORT_BURST_WINDOW_MINUTES, actor_user_id=event.user_id,
    )
    if count < EXPORT_BURST_THRESHOLD:
        return
    _upsert_alert(
        db, alert_type="export_burst", severity=AuditSeverity.WARNING,
        title="High-frequency data exports",
        description=f"{count} exports by the same user within {EXPORT_BURST_WINDOW_MINUTES} minutes.",
        organization_id=event.organization_id, store_id=event.store_id, actor_user_id=event.user_id,
        related_event=event,
    )


# --------------------------------------------------------------------------- #
# Lifecycle (section 17) — status transitions only; alerts are never deleted.
# --------------------------------------------------------------------------- #
_ALLOWED_TRANSITIONS = {
    (SecurityAlertStatus.OPEN, SecurityAlertStatus.ACKNOWLEDGED),
    (SecurityAlertStatus.OPEN, SecurityAlertStatus.DISMISSED),
    (SecurityAlertStatus.OPEN, SecurityAlertStatus.RESOLVED),
    (SecurityAlertStatus.ACKNOWLEDGED, SecurityAlertStatus.RESOLVED),
    (SecurityAlertStatus.ACKNOWLEDGED, SecurityAlertStatus.DISMISSED),
}


def _transition(
    db: Session, alert: SecurityAlert, target: SecurityAlertStatus, actor: User,
    ts_field: str, by_field: str, event_type: AuditEventType,
) -> SecurityAlert:
    current = SecurityAlertStatus(alert.status)
    if current == target:
        return alert  # idempotent no-op — repeated identical requests succeed quietly
    if (current, target) not in _ALLOWED_TRANSITIONS:
        raise ValidationAppError(
            "لا يمكن تغيير حالة التنبيه بهذا الشكل.",
            f"Cannot transition alert from '{current.value}' to '{target.value}'.",
        )
    from app.services.audit_service import AuditService

    alert.status = target.value
    setattr(alert, ts_field, _now())
    setattr(alert, by_field, actor.id)
    AuditService.record(
        db, event_type=event_type.value, actor_id=actor.id,
        organization_id=alert.organization_id, store_id=alert.store_id,
        entity_type="security_alert", entity_id=alert.id,
        result=AuditResult.SUCCESS,
        metadata={"alert_type": alert.alert_type, "from_status": current.value, "to_status": target.value},
    )
    return alert


def acknowledge(db: Session, alert: SecurityAlert, actor: User) -> SecurityAlert:
    return _transition(db, alert, SecurityAlertStatus.ACKNOWLEDGED, actor,
                       "acknowledged_at", "acknowledged_by_id", AuditEventType.SECURITY_ALERT_ACKNOWLEDGED)


def resolve(db: Session, alert: SecurityAlert, actor: User) -> SecurityAlert:
    return _transition(db, alert, SecurityAlertStatus.RESOLVED, actor,
                       "resolved_at", "resolved_by_id", AuditEventType.SECURITY_ALERT_RESOLVED)


def dismiss(db: Session, alert: SecurityAlert, actor: User) -> SecurityAlert:
    return _transition(db, alert, SecurityAlertStatus.DISMISSED, actor,
                       "dismissed_at", "dismissed_by_id", AuditEventType.SECURITY_ALERT_DISMISSED)
