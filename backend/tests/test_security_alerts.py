"""Phase 7 — Security Alerts: detection rules, deduplication, lifecycle,
and scope isolation."""

from __future__ import annotations

from sqlalchemy import select

from app.core.audit_taxonomy import AuditResult
from app.models.security_alert import SecurityAlert
from app.services.audit_service import AuditService
from app.services.security_alert_service import (
    FAILED_LOGIN_BURST_THRESHOLD,
    PERMISSION_DENIAL_BURST_THRESHOLD,
)
from tests.test_audit_trail import _headers, audit_client  # noqa: F401


def test_failed_login_burst_creates_alert(audit_client):  # noqa: F811
    with audit_client.session_factory() as db:
        for _ in range(FAILED_LOGIN_BURST_THRESHOLD):
            AuditService.record(
                db, event_type="login_failed", actor_id=None,
                entity_type="user", result=AuditResult.FAILURE, ip_address="198.51.100.7",
            )
        db.commit()
        alerts = db.execute(select(SecurityAlert).where(SecurityAlert.alert_type == "failed_login_burst")).scalars().all()
    assert len(alerts) == 1
    assert alerts[0].severity == "critical"
    # The rule must not expose which email(s) were attempted.
    assert "email" not in str(alerts[0].alert_metadata)


def test_failed_login_burst_does_not_expose_email(audit_client):  # noqa: F811
    with audit_client.session_factory() as db:
        for _ in range(FAILED_LOGIN_BURST_THRESHOLD):
            AuditService.record(
                db, event_type="login_failed", actor_id=None,
                entity_type="user", result=AuditResult.FAILURE, ip_address="198.51.100.9",
                metadata={"attempted_email": "victim@example.com"},
            )
        db.commit()
        alert = db.execute(
            select(SecurityAlert).where(SecurityAlert.alert_type == "failed_login_burst")
        ).scalars().first()
    assert "victim@example.com" not in (alert.title + alert.description + str(alert.alert_metadata))


def test_repeated_permission_denials_creates_alert(audit_client):  # noqa: F811
    ids = audit_client.ids
    with audit_client.session_factory() as db:
        for _ in range(PERMISSION_DENIAL_BURST_THRESHOLD):
            AuditService.record(
                db, event_type="permission_denied", actor_id=ids["viewer"],
                organization_id=ids["org_a"], entity_type="permission", result=AuditResult.BLOCKED,
            )
        db.commit()
        alerts = db.execute(
            select(SecurityAlert).where(SecurityAlert.alert_type == "repeated_permission_denials")
        ).scalars().all()
    assert len(alerts) == 1
    assert alerts[0].actor_user_id == ids["viewer"]


def test_sensitive_permission_change_creates_critical_alert(audit_client):  # noqa: F811
    ids = audit_client.ids
    with audit_client.session_factory() as db:
        AuditService.record(
            db, event_type="membership_role_changed", actor_id=ids["org_admin"],
            target_user_id=ids["viewer"], organization_id=ids["org_a"],
            entity_type="organization_user", entity_id=ids["viewer"], result=AuditResult.SUCCESS,
        )
        db.commit()
        alert = db.execute(
            select(SecurityAlert).where(SecurityAlert.alert_type == "sensitive_permission_change")
        ).scalars().first()
    assert alert is not None
    assert alert.severity == "critical"


def test_duplicate_equivalent_events_aggregate_not_duplicate(audit_client):  # noqa: F811
    ids = audit_client.ids
    with audit_client.session_factory() as db:
        for _ in range(3):
            AuditService.record(
                db, event_type="membership_role_changed", actor_id=ids["org_admin"],
                target_user_id=ids["viewer"], organization_id=ids["org_a"],
                entity_type="organization_user", entity_id=ids["viewer"], result=AuditResult.SUCCESS,
            )
        db.commit()
        alerts = db.execute(
            select(SecurityAlert).where(SecurityAlert.alert_type == "sensitive_permission_change")
        ).scalars().all()
    assert len(alerts) == 1
    # The fixture itself seeds one matching membership_role_changed event
    # (same actor/target/org), so 3 more aggregate onto it: 1 + 3 = 4.
    assert alerts[0].event_count == 4


def test_alert_lifecycle_acknowledge_resolve(audit_client):  # noqa: F811
    ids = audit_client.ids
    with audit_client.session_factory() as db:
        AuditService.record(
            db, event_type="membership_role_changed", actor_id=ids["org_admin"],
            target_user_id=ids["viewer"], organization_id=ids["org_a"],
            entity_type="organization_user", entity_id=ids["viewer"], result=AuditResult.SUCCESS,
        )
        db.commit()
        alert_id = db.execute(select(SecurityAlert.id)).scalars().first()

    headers = _headers(ids["org_admin"])
    ack = audit_client.post(f"/api/security-alerts/{alert_id}/acknowledge", headers=headers)
    assert ack.status_code == 200
    assert ack.json()["data"]["status"] == "acknowledged"

    resolve = audit_client.post(f"/api/security-alerts/{alert_id}/resolve", headers=headers)
    assert resolve.status_code == 200
    assert resolve.json()["data"]["status"] == "resolved"

    with audit_client.session_factory() as db:
        alert = db.get(SecurityAlert, alert_id)
        assert alert.acknowledged_by_id == ids["org_admin"]
        assert alert.resolved_by_id == ids["org_admin"]
        # Lifecycle actions must themselves be recorded as new audit events —
        # never as edits to the alert's own history.
        from app.models.audit_log import AuditLog

        lifecycle_events = db.execute(
            select(AuditLog.action).where(
                AuditLog.entity_type == "security_alert", AuditLog.entity_id == alert_id,
            )
        ).scalars().all()
        assert "security_alert_acknowledged" in lifecycle_events
        assert "security_alert_resolved" in lifecycle_events


def test_invalid_status_transition_rejected(audit_client):  # noqa: F811
    ids = audit_client.ids
    with audit_client.session_factory() as db:
        AuditService.record(
            db, event_type="membership_role_changed", actor_id=ids["org_admin"],
            target_user_id=ids["viewer"], organization_id=ids["org_a"],
            entity_type="organization_user", entity_id=ids["viewer"], result=AuditResult.SUCCESS,
        )
        db.commit()
        alert_id = db.execute(select(SecurityAlert.id)).scalars().first()

    headers = _headers(ids["org_admin"])
    resolved = audit_client.post(f"/api/security-alerts/{alert_id}/resolve", headers=headers)
    assert resolved.status_code == 200
    # Resolved -> acknowledged is not a valid forward transition.
    bad = audit_client.post(f"/api/security-alerts/{alert_id}/acknowledge", headers=headers)
    assert bad.status_code == 422


def test_repeated_identical_action_is_idempotent(audit_client):  # noqa: F811
    ids = audit_client.ids
    with audit_client.session_factory() as db:
        AuditService.record(
            db, event_type="membership_role_changed", actor_id=ids["org_admin"],
            target_user_id=ids["viewer"], organization_id=ids["org_a"],
            entity_type="organization_user", entity_id=ids["viewer"], result=AuditResult.SUCCESS,
        )
        db.commit()
        alert_id = db.execute(select(SecurityAlert.id)).scalars().first()

    headers = _headers(ids["org_admin"])
    first = audit_client.post(f"/api/security-alerts/{alert_id}/acknowledge", headers=headers)
    second = audit_client.post(f"/api/security-alerts/{alert_id}/acknowledge", headers=headers)
    assert first.status_code == 200
    assert second.status_code == 200
    assert second.json()["data"]["status"] == "acknowledged"


def test_org_admin_cannot_act_on_other_org_alert(audit_client):  # noqa: F811
    ids = audit_client.ids
    with audit_client.session_factory() as db:
        AuditService.record(
            db, event_type="admin_store_access", actor_id=ids["global_admin"],
            organization_id=ids["org_b"], store_id=ids["store_b"],
            entity_type="store", entity_id=ids["store_b"], result=AuditResult.SUCCESS,
        )
        db.commit()
        alert_id = db.execute(
            select(SecurityAlert.id).where(SecurityAlert.organization_id == ids["org_b"])
        ).scalars().first()

    r = audit_client.post(f"/api/security-alerts/{alert_id}/acknowledge", headers=_headers(ids["org_admin"]))
    assert r.status_code == 404  # non-enumerating: out-of-scope alerts look absent


def test_analyst_cannot_read_alerts(audit_client):  # noqa: F811
    ids = audit_client.ids
    r = audit_client.get("/api/security-alerts", headers=_headers(ids["analyst"]))
    assert r.status_code == 403


def test_open_alert_count_endpoint(audit_client):  # noqa: F811
    ids = audit_client.ids
    with audit_client.session_factory() as db:
        AuditService.record(
            db, event_type="membership_role_changed", actor_id=ids["org_admin"],
            target_user_id=ids["viewer"], organization_id=ids["org_a"],
            entity_type="organization_user", entity_id=ids["viewer"], result=AuditResult.SUCCESS,
        )
        db.commit()
    r = audit_client.get("/api/security-alerts/open-count", headers=_headers(ids["org_admin"]))
    assert r.status_code == 200
    assert r.json()["data"]["open_count"] >= 1
