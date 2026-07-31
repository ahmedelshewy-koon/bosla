"""Integrations catalog, custom API connections, RBAC, and safe responses."""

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
from app.services.integrations_service import PROVIDER_CATALOG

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
    ("POST", "/api/integrations/custom", {
        "display_name": "CRM",
        "base_url": "https://api.example.com",
        "auth_type": "none",
    }),
    ("POST", "/api/integrations/custom/test", {
        "display_name": "CRM",
        "base_url": "https://api.example.com",
        "auth_type": "none",
    }),
    ("PATCH", "/api/integrations/custom/custom_missing", {"display_name": "CRM 2"}),
    ("DELETE", "/api/integrations/custom/custom_missing", None),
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
    assert providers == set(PROVIDER_CATALOG)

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
        "provider", "display_name", "category", "implemented", "custom",
        "status", "enabled", "description", "base_url", "auth_type",
        "auth_header", "method", "endpoint_path", "query_params", "headers",
        "body", "has_secret", "preset",
        "account_identifier", "last_tested_at", "last_success_at",
        "last_error", "updated_at",
    }

    for provider in set(PROVIDER_CATALOG) - {"ga4"}:
        row = rows[provider]
        assert row["implemented"] is False
        assert row["status"] == "coming_soon"
        assert row["enabled"] is False
        assert row["account_identifier"] is None


def test_admin_can_create_update_and_delete_custom_api_without_exposing_secret(client):
    headers = _admin(client)
    create = client.post(
        "/api/integrations/custom",
        headers=headers,
        json={
            "display_name": "Warehouse API",
            "description": "Stock synchronization",
            "base_url": "https://warehouse.example.com/v1/",
            "category": "ecommerce",
            "auth_type": "api_key",
            "auth_header": "X-Warehouse-Key",
            "secret": "super-secret-value",
            "preset": "webhook",
            "method": "POST",
            "endpoint_path": "/inventory/sync",
            "query_params": {"dry_run": "true"},
            "headers": {"Accept": "application/json"},
            "body": {"warehouse": "cairo"},
        },
    )
    assert create.status_code == 200, create.text
    row = create.json()["data"]
    provider = row["provider"]
    assert provider.startswith("custom_")
    assert row["custom"] is True
    assert row["base_url"] == "https://warehouse.example.com/v1"
    assert row["has_secret"] is True
    assert row["method"] == "POST"
    assert row["endpoint_path"] == "/inventory/sync"
    assert row["query_params"] == {"dry_run": "true"}
    assert row["headers"] == {"Accept": "application/json"}
    assert row["body"] == {"warehouse": "cairo"}
    assert "secret" not in row
    assert "encrypted_secret" not in row
    assert "super-secret-value" not in create.text

    listed = client.get("/api/integrations", headers=headers).json()["data"]
    assert any(item["provider"] == provider for item in listed)
    assert "super-secret-value" not in str(listed)

    update = client.patch(
        f"/api/integrations/custom/{provider}",
        headers=headers,
        json={"display_name": "Warehouse v2", "base_url": "https://warehouse.example.com/v2"},
    )
    assert update.status_code == 200, update.text
    assert update.json()["data"]["display_name"] == "Warehouse v2"
    assert update.json()["data"]["has_secret"] is True

    delete = client.delete(f"/api/integrations/custom/{provider}", headers=headers)
    assert delete.status_code == 200
    assert delete.json()["data"]["deleted"] is True
    assert client.get(f"/api/integrations/{provider}", headers=headers).status_code == 404


def test_custom_api_requires_secret_when_authentication_is_enabled(client):
    response = client.post(
        "/api/integrations/custom",
        headers=_admin(client),
        json={
            "display_name": "Protected API",
            "base_url": "https://api.example.com",
            "auth_type": "bearer",
        },
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_admin_can_test_custom_request_and_receive_safe_preview(client, monkeypatch):
    from app.schemas.integrations import CustomIntegrationTestResult
    from app.services import custom_api_client

    monkeypatch.setattr(
        custom_api_client,
        "execute_test_request",
        lambda **kwargs: CustomIntegrationTestResult(
            ok=True,
            status_code=200,
            duration_ms=18,
            content_type="application/json",
            body_preview={"received": kwargs["body"]},
        ),
    )
    response = client.post(
        "/api/integrations/custom/test",
        headers=_admin(client),
        json={
            "display_name": "Orders API",
            "base_url": "https://api.example.com/v1",
            "method": "POST",
            "endpoint_path": "/orders",
            "query_params": {"limit": "10"},
            "headers": {"Accept": "application/json"},
            "body": {"status": "new"},
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()["data"]
    assert result["ok"] is True
    assert result["status_code"] == 200
    assert result["body_preview"] == {"received": {"status": "new"}}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("endpoint_path", "https://evil.example/path"),
        ("headers", {"Authorization": "raw-secret"}),
        ("headers", {"Host": "internal.example"}),
    ],
)
def test_custom_request_rejects_unsafe_request_configuration(client, field, value):
    response = client.post(
        "/api/integrations/custom/test",
        headers=_admin(client),
        json={
            "display_name": "Unsafe API",
            "base_url": "https://api.example.com",
            field: value,
        },
    )
    assert response.status_code == 422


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
        "google_subject_id", "ga4_property_id", "ga4_property_name", "site_domain",
        "last_tested_at", "last_success_at",
        "last_sync_at", "last_error", "updated_at",
    }
