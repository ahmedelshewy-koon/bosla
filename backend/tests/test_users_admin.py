"""Admin user management: RBAC, CRUD, safety rails, session revocation."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.config import settings
from app.core.security import hash_password
from app.database.session import Base, get_db
from app.main import app
from app.models.audit_log import AuditLog
from app.models.user import User

COOKIE = settings.REFRESH_COOKIE_NAME
PASSWORD = "Passw0rd!"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    engine = create_engine(f"sqlite:///{tmp_path / 'users.db'}")
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    def override_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    with TestSession() as db:
        db.add(User(name="Admin", email="admin@example.com",
                    password_hash=hash_password(PASSWORD), role="admin", is_active=True))
        db.add(User(name="Analyst", email="analyst@example.com",
                    password_hash=hash_password(PASSWORD), role="analyst", is_active=True))
        db.add(User(name="Viewer", email="viewer@example.com",
                    password_hash=hash_password(PASSWORD), role="viewer", is_active=True))
        db.commit()

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as c:
            c.session_factory = TestSession  # type: ignore[attr-defined]
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)


def _login(client, email, password=PASSWORD):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["data"]["tokens"]["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _admin(client):
    return _auth(_login(client, "admin@example.com"))


def _user_id(client, email):
    with client.session_factory() as db:
        return db.execute(select(User.id).where(User.email == email)).scalar_one()


ENDPOINTS = [
    ("GET", "/api/users", None),
    ("POST", "/api/users", {"name": "X", "email": "x@example.com",
                            "role": "viewer", "password": "Passw0rd1"}),
    ("PATCH", "/api/users/1", {"name": "Y"}),
    ("POST", "/api/users/1/reset-password", {"password": "Passw0rd1"}),
    ("POST", "/api/users/1/revoke-sessions", None),
    ("GET", "/api/users/1/sessions", None),
]


def _call(client, method, url, body, headers=None):
    return client.request(method, url, json=body, headers=headers or {})


def test_anonymous_gets_401_on_every_endpoint(client):
    for method, url, body in ENDPOINTS:
        r = _call(client, method, url, body)
        assert r.status_code == 401, (method, url, r.status_code)


@pytest.mark.parametrize("email", ["analyst@example.com", "viewer@example.com"])
def test_non_admin_gets_403_on_every_endpoint(client, email):
    headers = _auth(_login(client, email))
    for method, url, body in ENDPOINTS:
        r = _call(client, method, url, body, headers)
        assert r.status_code == 403, (method, url, r.status_code)
        assert r.json()["error"]["code"] == "FORBIDDEN"


def test_create_list_search_and_filters(client):
    headers = _admin(client)

    r = client.post("/api/users", json={
        "name": "Sara Ahmed", "email": "  Sara.Ahmed@Example.COM ",
        "role": "viewer", "password": "Str0ngpass", "is_active": True,
    }, headers=headers)
    assert r.status_code == 200, r.text
    created = r.json()["data"]
    assert created["email"] == "sara.ahmed@example.com"  # normalized
    assert created["role"] == "viewer"
    assert created["is_active"] is True
    assert "password_hash" not in created

    # Full list
    r = client.get("/api/users", headers=headers)
    data = r.json()["data"]
    assert data["total"] == 4
    assert data["active_total"] == 4
    assert data["admin_total"] == 1
    assert data["pages"] == 1
    assert {u["email"] for u in data["items"]} >= {"sara.ahmed@example.com"}

    # Search by name fragment (case-insensitive)
    r = client.get("/api/users", params={"q": "SARA"}, headers=headers)
    data = r.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["name"] == "Sara Ahmed"

    # Search by email fragment
    r = client.get("/api/users", params={"q": "viewer@"}, headers=headers)
    assert r.json()["data"]["total"] == 1

    # Role filter
    r = client.get("/api/users", params={"role": "viewer"}, headers=headers)
    data = r.json()["data"]
    assert data["total"] == 2
    assert all(u["role"] == "viewer" for u in data["items"])

    # is_active filter
    target_id = created["id"]
    client.patch(f"/api/users/{target_id}", json={"is_active": False}, headers=headers)
    r = client.get("/api/users", params={"is_active": "false"}, headers=headers)
    data = r.json()["data"]
    assert data["total"] == 1
    assert data["items"][0]["id"] == target_id

    # Pagination shape
    r = client.get("/api/users", params={"page": 1, "page_size": 2}, headers=headers)
    data = r.json()["data"]
    assert len(data["items"]) == 2
    assert data["pages"] == 2
    assert data["page_size"] == 2

    # Audit rows recorded
    with client.session_factory() as db:
        actions = [a.action for a in db.execute(select(AuditLog)).scalars().all()]
    assert "users.create" in actions
    assert "users.update" in actions


def test_email_uniqueness_is_case_insensitive(client):
    headers = _admin(client)
    r = client.post("/api/users", json={
        "name": "Dup", "email": "ANALYST@example.com",
        "role": "viewer", "password": "Str0ngpass",
    }, headers=headers)
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert err["message_ar"] and err["message_en"]

    # Also enforced on update
    viewer_id = _user_id(client, "viewer@example.com")
    r = client.patch(f"/api/users/{viewer_id}",
                     json={"email": "Admin@Example.com"}, headers=headers)
    assert r.status_code == 422


@pytest.mark.parametrize("bad", ["short1A", "onlyletters", "12345678", "Ab1"])
def test_password_policy_rejected(client, bad):
    headers = _admin(client)
    r = client.post("/api/users", json={
        "name": "P", "email": f"p{len(bad)}@example.com", "role": "viewer", "password": bad,
    }, headers=headers)
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["message_ar"] and err["message_en"]

    viewer_id = _user_id(client, "viewer@example.com")
    r = client.post(f"/api/users/{viewer_id}/reset-password",
                    json={"password": bad}, headers=headers)
    assert r.status_code == 422


def test_invalid_role_rejected(client):
    headers = _admin(client)
    for role in ("analyst", "superuser"):
        r = client.post("/api/users", json={
            "name": "R", "email": f"{role}@example.com", "role": role, "password": "Str0ngpass",
        }, headers=headers)
        assert r.status_code == 422


def test_admin_cannot_deactivate_self(client):
    headers = _admin(client)
    admin_id = _user_id(client, "admin@example.com")
    r = client.patch(f"/api/users/{admin_id}", json={"is_active": False}, headers=headers)
    assert r.status_code == 422
    err = r.json()["error"]
    assert "own account" in err["message_en"]
    assert err["message_ar"]


def test_last_active_admin_cannot_be_deactivated_or_demoted(client):
    headers = _admin(client)
    admin_id = _user_id(client, "admin@example.com")

    # Demoting the only active admin is blocked.
    r = client.patch(f"/api/users/{admin_id}", json={"role": "analyst"}, headers=headers)
    assert r.status_code == 422
    assert "last active admin" in r.json()["error"]["message_en"]

    # Add a second admin, deactivate them, then the first is again the last one.
    r = client.post("/api/users", json={
        "name": "Admin2", "email": "admin2@example.com",
        "role": "admin", "password": "Str0ngpass",
    }, headers=headers)
    admin2_id = r.json()["data"]["id"]

    # With two active admins, demoting admin2 works.
    r = client.patch(f"/api/users/{admin2_id}", json={"role": "viewer"}, headers=headers)
    assert r.status_code == 200
    assert r.json()["data"]["role"] == "viewer"

    # First admin is the last active admin again: deactivation (by another
    # hypothetical path) and demotion both blocked.
    r = client.patch(f"/api/users/{admin_id}", json={"role": "viewer"}, headers=headers)
    assert r.status_code == 422
    r = client.patch(f"/api/users/{admin_id}", json={"is_active": False}, headers=headers)
    assert r.status_code == 422  # self-deactivation rule also applies


def test_deactivating_user_revokes_their_sessions(client):
    # Target logs in first — their refresh cookie is now in the client jar.
    _login(client, "analyst@example.com")
    analyst_cookie = client.cookies.get(COOKIE)
    assert analyst_cookie

    headers = _admin(client)
    analyst_id = _user_id(client, "analyst@example.com")
    r = client.patch(f"/api/users/{analyst_id}", json={"is_active": False}, headers=headers)
    assert r.status_code == 200
    assert r.json()["data"]["is_active"] is False

    client.cookies.set(COOKIE, analyst_cookie, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401


def test_role_change_revokes_sessions(client):
    _login(client, "analyst@example.com")
    analyst_cookie = client.cookies.get(COOKIE)

    headers = _admin(client)
    analyst_id = _user_id(client, "analyst@example.com")
    r = client.patch(f"/api/users/{analyst_id}", json={"role": "viewer"}, headers=headers)
    assert r.status_code == 200

    client.cookies.set(COOKIE, analyst_cookie, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401


def test_password_reset_revokes_sessions(client):
    _login(client, "viewer@example.com")
    viewer_cookie = client.cookies.get(COOKIE)

    headers = _admin(client)
    viewer_id = _user_id(client, "viewer@example.com")
    r = client.post(f"/api/users/{viewer_id}/reset-password",
                    json={"password": "NewPassw0rd"}, headers=headers)
    assert r.status_code == 200
    assert r.json()["data"]["revoked_sessions"] >= 1

    client.cookies.set(COOKIE, viewer_cookie, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401

    # Old password no longer works; the new one does.
    r = client.post("/api/auth/login",
                    json={"email": "viewer@example.com", "password": PASSWORD})
    assert r.status_code == 401
    _login(client, "viewer@example.com", "NewPassw0rd")


def test_revoke_sessions_endpoint(client):
    _login(client, "analyst@example.com")
    analyst_cookie = client.cookies.get(COOKIE)

    headers = _admin(client)
    analyst_id = _user_id(client, "analyst@example.com")
    r = client.post(f"/api/users/{analyst_id}/revoke-sessions", headers=headers)
    assert r.status_code == 200
    assert r.json()["data"]["revoked_sessions"] >= 1

    client.cookies.set(COOKIE, analyst_cookie, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401


def test_sessions_listing_contains_safe_metadata_only(client):
    _login(client, "analyst@example.com")
    headers = _admin(client)
    analyst_id = _user_id(client, "analyst@example.com")
    r = client.get(f"/api/users/{analyst_id}/sessions", headers=headers)
    assert r.status_code == 200
    data = r.json()["data"]
    assert data["user_id"] == analyst_id
    assert len(data["sessions"]) >= 1
    s = data["sessions"][0]
    assert set(s) == {"id", "family_id", "created_at", "expires_at", "revoked_at",
                      "last_used_at", "ip", "user_agent", "active"}
    assert "token_hash" not in r.text
    assert "password_hash" not in r.text


def test_no_response_ever_contains_password_hash(client):
    headers = _admin(client)
    analyst_id = _user_id(client, "analyst@example.com")
    responses = [
        client.get("/api/users", headers=headers),
        client.post("/api/users", json={
            "name": "Z", "email": "z@example.com", "role": "viewer",
            "password": "Str0ngpass"}, headers=headers),
        client.patch(f"/api/users/{analyst_id}", json={"name": "A2"}, headers=headers),
        client.post(f"/api/users/{analyst_id}/reset-password",
                    json={"password": "NewPassw0rd"}, headers=headers),
        client.post(f"/api/users/{analyst_id}/revoke-sessions", headers=headers),
        client.get(f"/api/users/{analyst_id}/sessions", headers=headers),
    ]
    for r in responses:
        assert r.status_code == 200, r.text
        assert "password_hash" not in r.text
        assert "token_hash" not in r.text


def test_missing_user_404(client):
    headers = _admin(client)
    assert client.patch("/api/users/9999", json={"name": "X"},
                        headers=headers).status_code == 404
    assert client.get("/api/users/9999/sessions", headers=headers).status_code == 404
