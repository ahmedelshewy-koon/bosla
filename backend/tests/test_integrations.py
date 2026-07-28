"""Integrations foundation: RBAC, safe responses, GSC/WhatsApp coming-soon
state. GA4's OAuth connect/status/property-selection/disconnect flow has its
own thorough coverage in test_ga4_oauth.py — this file only checks the
provider-agnostic list/detail surface and that GA4's generic list row stays
safe."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.config import settings
from app.core.security import hash_password
from app.database.session import Base, get_db
from app.main import app
from app.models.user import User

PASSWORD = "Passw0rd!"


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    engine = create_engine(f"sqlite:///{tmp_path / 'integrations.db'}")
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


def _analyst(client):
    return _auth(_login(client, "analyst@example.com"))


def _viewer(client):
    return _auth(_login(client, "viewer@example.com"))


# --------------------------------------------------------------------------- #
# Anonymous / RBAC
# --------------------------------------------------------------------------- #
WRITE_ENDPOINTS = [
    ("POST", "/api/integrations/ga4/oauth/start", None),
    ("PUT", "/api/integrations/ga4/property", {"account_id": "1", "property_id": "1"}),
    ("POST", "/api/integrations/ga4/test", None),
    ("POST", "/api/integrations/ga4/disconnect", None),
]


def test_anonymous_gets_401_on_every_endpoint(client):
    r = client.get("/api/integrations")
    assert r.status_code == 401
    r = client.get("/api/integrations/ga4")
    assert r.status_code == 401
    r = client.get("/api/integrations/ga4/status")
    assert r.status_code == 401
    r = client.get("/api/integrations/ga4/properties")
    assert r.status_code == 401
    for method, url, body in WRITE_ENDPOINTS:
        r = client.request(method, url, json=body)
        assert r.status_code == 401, (method, url)


@pytest.mark.parametrize("auth_fn", [_analyst, _viewer])
def test_analyst_and_viewer_can_read_but_not_write(client, auth_fn):
    headers = auth_fn(client)

    r = client.get("/api/integrations", headers=headers)
    assert r.status_code == 200, r.text
    providers = {row["provider"] for row in r.json()["data"]}
    assert providers == {"ga4", "google_search_console", "whatsapp"}

    r = client.get("/api/integrations/ga4", headers=headers)
    assert r.status_code == 200
    r = client.get("/api/integrations/ga4/status", headers=headers)
    assert r.status_code == 200

    for method, url, body in WRITE_ENDPOINTS:
        r = client.request(method, url, json=body, headers=headers)
        assert r.status_code == 403, (method, url, r.status_code)
        assert r.json()["error"]["code"] == "FORBIDDEN"

    # Reading the live Google property list is an admin-only action too.
    r = client.get("/api/integrations/ga4/properties", headers=headers)
    assert r.status_code == 403


def test_unknown_provider_is_404(client):
    headers = _viewer(client)
    r = client.get("/api/integrations/not-a-real-provider", headers=headers)
    assert r.status_code == 404


# --------------------------------------------------------------------------- #
# Default / coming-soon state
# --------------------------------------------------------------------------- #
def test_list_default_state(client):
    headers = _viewer(client)
    rows = {row["provider"]: row for row in client.get("/api/integrations", headers=headers).json()["data"]}

    ga4 = rows["ga4"]
    assert ga4["implemented"] is True
    assert ga4["status"] == "not_connected"
    assert ga4["enabled"] is False
    assert ga4["account_identifier"] is None
    # Never exposes internal keys — only the documented safe fields.
    assert set(ga4.keys()) == {
        "provider", "category", "implemented", "status", "enabled",
        "account_identifier", "last_tested_at", "last_success_at",
        "last_error", "updated_at",
    }

    for provider in ("google_search_console", "whatsapp"):
        row = rows[provider]
        assert row["implemented"] is False
        assert row["status"] == "coming_soon"
        assert row["enabled"] is False
        assert row["account_identifier"] is None


def test_ga4_status_default_state(client):
    headers = _viewer(client)
    r = client.get("/api/integrations/ga4/status", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["status"] == "not_connected"
    assert data["enabled"] is False
    assert data["google_account_email"] is None
    assert data["ga4_property_id"] is None
    # Never exposes a token/secret field.
    assert set(data.keys()) == {
        "provider", "status", "enabled", "google_account_email", "ga4_account_id",
        "ga4_property_id", "site_domain", "last_tested_at", "last_success_at",
        "last_sync_at", "last_error", "updated_at",
    }
