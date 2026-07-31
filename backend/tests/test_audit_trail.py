"""Phase 7 — Audit Trail: authorization scope, immutability, list/detail/
summary, export, and query-count behavior."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.config import settings
from app.core.security import create_token, hash_password
from app.database.session import Base, get_db
from app.main import app
from app.models.audit_log import AuditLog
from app.models.tenant import Organization, OrganizationMembership, Store, StoreMembership
from app.models.user import User
from app.services.audit_service import AuditService


@pytest.fixture()
def audit_client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    engine = create_engine(f"sqlite:///{tmp_path / 'audit.db'}")
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, expire_on_commit=False)

    with TestSession() as db:
        global_admin = User(name="Global Admin", email="global@example.com",
                            password_hash=hash_password("Passw0rd!"), role="admin", is_active=True)
        org_admin = User(name="Org Admin", email="orgadmin@example.com",
                         password_hash=hash_password("Passw0rd!"), role="viewer", is_active=True)
        store_admin = User(name="Store Admin", email="storeadmin@example.com",
                           password_hash=hash_password("Passw0rd!"), role="viewer", is_active=True)
        analyst = User(name="Analyst", email="analyst@example.com",
                       password_hash=hash_password("Passw0rd!"), role="viewer", is_active=True)
        viewer = User(name="Viewer", email="viewer@example.com",
                     password_hash=hash_password("Passw0rd!"), role="viewer", is_active=True)
        db.add_all([global_admin, org_admin, store_admin, analyst, viewer])
        db.flush()

        org_a = Organization(name="Org A", slug="org-a", is_active=True)
        org_b = Organization(name="Org B", slug="org-b", is_active=True)
        db.add_all([org_a, org_b])
        db.flush()

        store_a = Store(organization_id=org_a.id, name="Store A", slug="a",
                        timezone="Asia/Riyadh", currency="SAR", is_active=True)
        store_b = Store(organization_id=org_b.id, name="Store B", slug="b",
                        timezone="Asia/Riyadh", currency="SAR", is_active=True)
        db.add_all([store_a, store_b])
        db.flush()

        db.add_all([
            OrganizationMembership(organization_id=org_a.id, user_id=org_admin.id, role="admin", is_active=True),
            OrganizationMembership(organization_id=org_a.id, user_id=store_admin.id, role="viewer", is_active=True),
            OrganizationMembership(organization_id=org_a.id, user_id=analyst.id, role="viewer", is_active=True),
            OrganizationMembership(organization_id=org_a.id, user_id=viewer.id, role="viewer", is_active=True),
        ])
        db.flush()
        db.add_all([
            StoreMembership(store_id=store_a.id, user_id=store_admin.id, role="admin", is_active=True),
            StoreMembership(store_id=store_a.id, user_id=analyst.id, role="analyst", is_active=True),
            StoreMembership(store_id=store_a.id, user_id=viewer.id, role="viewer", is_active=True),
        ])

        # Seed audit events across both orgs/stores.
        AuditService.record(db, event_type="admin_store_access", actor_id=global_admin.id,
                            organization_id=org_a.id, store_id=store_a.id, entity_type="store", entity_id=store_a.id)
        AuditService.record(db, event_type="membership_role_changed", actor_id=org_admin.id,
                            target_user_id=viewer.id, organization_id=org_a.id,
                            entity_type="organization_user", entity_id=viewer.id)
        AuditService.record(db, event_type="admin_store_access", actor_id=global_admin.id,
                            organization_id=org_b.id, store_id=store_b.id, entity_type="store", entity_id=store_b.id)
        db.commit()

        ids = {
            "global_admin": global_admin.id, "org_admin": org_admin.id, "store_admin": store_admin.id,
            "analyst": analyst.id, "viewer": viewer.id,
            "org_a": org_a.id, "org_b": org_b.id, "store_a": store_a.id, "store_b": store_b.id,
        }

    def override_db():
        with TestSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            client.session_factory = TestSession  # type: ignore[attr-defined]
            client.ids = ids  # type: ignore[attr-defined]
            client.engine = engine  # type: ignore[attr-defined]
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def _headers(user_id: int, role: str = "viewer") -> dict[str, str]:
    return {"Authorization": f"Bearer {create_token(user_id, 'access', {'role': role})}"}


# --------------------------------------------------------------------------- #
# Authorization / scope
# --------------------------------------------------------------------------- #
def test_global_admin_sees_all_events(audit_client):
    ids = audit_client.ids
    r = audit_client.get("/api/audit-events", headers=_headers(ids["global_admin"], "admin"))
    assert r.status_code == 200
    assert r.json()["data"]["total"] >= 3


def test_organization_admin_scoped_to_own_org(audit_client):
    ids = audit_client.ids
    r = audit_client.get("/api/audit-events", headers=_headers(ids["org_admin"]))
    assert r.status_code == 200
    items = r.json()["data"]["items"]
    assert items
    assert all(i["organization"] is None or i["organization"]["id"] == ids["org_a"] for i in items)


def test_organization_admin_cannot_request_other_org(audit_client):
    ids = audit_client.ids
    r = audit_client.get(
        "/api/audit-events", headers=_headers(ids["org_admin"]),
        params={"organization_id": ids["org_b"]},
    )
    assert r.status_code == 403


def test_store_admin_scoped_to_own_store(audit_client):
    ids = audit_client.ids
    r = audit_client.get("/api/audit-events", headers=_headers(ids["store_admin"]))
    assert r.status_code == 200
    items = r.json()["data"]["items"]
    for i in items:
        assert i["store"] is None or i["store"]["id"] == ids["store_a"]


def test_store_admin_cannot_request_other_store(audit_client):
    ids = audit_client.ids
    r = audit_client.get(
        "/api/audit-events", headers=_headers(ids["store_admin"]),
        params={"store_id": ids["store_b"]},
    )
    assert r.status_code == 403


def test_analyst_denied_by_default(audit_client):
    ids = audit_client.ids
    r = audit_client.get("/api/audit-events", headers=_headers(ids["analyst"]))
    assert r.status_code == 403


def test_viewer_denied_by_default(audit_client):
    ids = audit_client.ids
    r = audit_client.get("/api/audit-events", headers=_headers(ids["viewer"]))
    assert r.status_code == 403


def test_forged_organization_id_header_is_ignored_by_scope(audit_client):
    """Frontend-supplied scope may narrow, never broaden — a forged
    organization_id outside the caller's real grants is rejected server-side
    regardless of any client-side claim."""
    ids = audit_client.ids
    r = audit_client.get(
        "/api/audit-events", headers=_headers(ids["store_admin"]),
        params={"organization_id": ids["org_b"]},
    )
    assert r.status_code == 403


# --------------------------------------------------------------------------- #
# Immutability
# --------------------------------------------------------------------------- #
def test_no_update_or_delete_routes_exist(audit_client):
    ids = audit_client.ids
    headers = _headers(ids["global_admin"], "admin")
    with audit_client.session_factory() as db:
        event_id = db.execute(select(AuditLog.id)).scalars().first()
    assert audit_client.put(f"/api/audit-events/{event_id}", headers=headers).status_code in (404, 405)
    assert audit_client.patch(f"/api/audit-events/{event_id}", headers=headers).status_code in (404, 405)
    assert audit_client.delete(f"/api/audit-events/{event_id}", headers=headers).status_code in (404, 405)


def test_audit_service_exposes_no_mutation_methods():
    assert not hasattr(AuditService, "update")
    assert not hasattr(AuditService, "delete")


# --------------------------------------------------------------------------- #
# Detail, summary, pagination, sorting, validation
# --------------------------------------------------------------------------- #
def test_event_detail_includes_related_events(audit_client):
    ids = audit_client.ids
    headers = _headers(ids["global_admin"], "admin")
    listed = audit_client.get("/api/audit-events", headers=headers).json()["data"]["items"]
    event_id = listed[0]["id"]
    r = audit_client.get(f"/api/audit-events/{event_id}", headers=headers)
    assert r.status_code == 200
    data = r.json()["data"]
    assert "related_by_request_id" in data
    assert "related_by_entity" in data
    assert "metadata" in data


def test_event_detail_not_found_returns_404_not_500(audit_client):
    ids = audit_client.ids
    r = audit_client.get("/api/audit-events/999999", headers=_headers(ids["global_admin"], "admin"))
    assert r.status_code == 404


def test_summary_endpoint_returns_bounded_shape(audit_client):
    ids = audit_client.ids
    r = audit_client.get("/api/audit-events/summary", headers=_headers(ids["global_admin"], "admin"))
    assert r.status_code == 200
    data = r.json()["data"]
    for key in ("total_events", "critical_events", "blocked_actions", "failed_logins",
                "permission_changes", "data_exports", "admin_store_access", "top_event_types", "daily_trend"):
        assert key in data


def test_invalid_sort_field_rejected(audit_client):
    ids = audit_client.ids
    r = audit_client.get(
        "/api/audit-events", headers=_headers(ids["global_admin"], "admin"),
        params={"sort_by": "password_hash"},
    )
    assert r.status_code == 422


def test_page_size_capped(audit_client):
    ids = audit_client.ids
    r = audit_client.get(
        "/api/audit-events", headers=_headers(ids["global_admin"], "admin"),
        params={"page_size": 500},
    )
    assert r.status_code == 422


def test_excessive_date_range_rejected(audit_client):
    ids = audit_client.ids
    r = audit_client.get(
        "/api/audit-events", headers=_headers(ids["global_admin"], "admin"),
        params={"date_from": "2020-01-01T00:00:00Z", "date_to": "2026-01-01T00:00:00Z"},
    )
    assert r.status_code == 422


def test_list_response_excludes_full_metadata(audit_client):
    """List rows carry a bounded preview only — full metadata is a detail-only
    concern (section 11)."""
    ids = audit_client.ids
    r = audit_client.get("/api/audit-events", headers=_headers(ids["global_admin"], "admin"))
    for item in r.json()["data"]["items"]:
        assert "metadata" not in item
        assert "metadata_preview" in item


def test_ip_masked_for_non_global_admin(audit_client):
    ids = audit_client.ids
    with audit_client.session_factory() as db:
        AuditService.record(
            db, event_type="login_succeeded", actor_id=ids["org_admin"],
            organization_id=ids["org_a"], entity_type="user", entity_id=ids["org_admin"],
            ip_address="203.0.113.42",
        )
        db.commit()
    r = audit_client.get("/api/audit-events", headers=_headers(ids["org_admin"]))
    ip_events = [i for i in r.json()["data"]["items"] if i["ip_address"]]
    assert ip_events
    for item in ip_events:
        assert item["ip_address"] != "203.0.113.42"
        assert item["ip_address"].endswith(".0")


def test_ip_unmasked_for_global_admin(audit_client):
    ids = audit_client.ids
    with audit_client.session_factory() as db:
        AuditService.record(
            db, event_type="login_succeeded", actor_id=ids["global_admin"],
            entity_type="user", entity_id=ids["global_admin"], ip_address="203.0.113.42",
        )
        db.commit()
    r = audit_client.get("/api/audit-events", headers=_headers(ids["global_admin"], "admin"))
    ips = [i["ip_address"] for i in r.json()["data"]["items"] if i["ip_address"]]
    assert "203.0.113.42" in ips


# --------------------------------------------------------------------------- #
# Performance: query-count assertion (section 11 / 29)
# --------------------------------------------------------------------------- #
def test_list_query_count_is_bounded_for_global_admin(audit_client):
    ids = audit_client.ids
    queries: list[str] = []

    def _count(conn, cursor, statement, *a, **kw):
        queries.append(statement)

    event.listen(audit_client.engine, "before_cursor_execute", _count)
    try:
        r = audit_client.get("/api/audit-events", headers=_headers(ids["global_admin"], "admin"))
        assert r.status_code == 200
    finally:
        event.remove(audit_client.engine, "before_cursor_execute", _count)
    # Global Admin: no scope-expansion query needed — exactly one COUNT + one
    # SELECT for the page (plus the auth lookup for the current user).
    select_like = [q for q in queries if q.strip().upper().startswith(("SELECT", "WITH"))]
    assert len(select_like) <= 4, f"expected a bounded query count, got {len(select_like)}: {select_like}"
