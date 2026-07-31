"""GA4 OAuth reporting integration: CSRF state, connect/callback, encrypted
token storage, refresh failure, property selection, test/disconnect, and a
"never leaks a secret" sweep across every GA4 endpoint response.

All Google HTTP calls are monkeypatched on ``app.services.google_oauth_client``
— no real network traffic.
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core import encryption
from app.core.config import settings
from app.core.security import hash_password
from app.database.session import Base, get_db
from app.main import app
from app.models.integration import Integration
from app.models.audit_log import AuditLog
from app.models.oauth_state import OAuthState
from app.models.user import User
from app.services import ga4_service, google_oauth_client
from app.services.google_oauth_client import GoogleApiError

PASSWORD = "Passw0rd!"
FAKE_REFRESH_TOKEN = "1//fake-refresh-token-should-never-appear-in-any-response"  # noqa: S105


@pytest.fixture()
def db_session_factory(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'ga4_oauth.db'}")
    Base.metadata.create_all(engine)
    return sessionmaker(bind=engine)


@pytest.fixture()
def client(db_session_factory, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    ga4_service._token_cache.clear()

    def override_db():
        db = db_session_factory()
        try:
            yield db
        finally:
            db.close()

    with db_session_factory() as db:
        db.add(User(name="Admin", email="admin@example.com",
                    password_hash=hash_password(PASSWORD), role="admin", is_active=True))
        db.add(User(name="Viewer", email="viewer@example.com",
                    password_hash=hash_password(PASSWORD), role="viewer", is_active=True))
        db.commit()

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)
        ga4_service._token_cache.clear()


def _login(client, email, password=PASSWORD):
    r = client.post("/api/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()["data"]["tokens"]["access_token"]


def _auth(token):
    return {"Authorization": f"Bearer {token}"}


def _admin(client):
    return _auth(_login(client, "admin@example.com"))


def _viewer(client):
    return _auth(_login(client, "viewer@example.com"))


def _raise_google_error(status_code=400, payload=None):
    def _fn(*args, **kwargs):
        raise GoogleApiError(status_code, payload or {"error": "invalid_grant"})
    return _fn


def test_google_client_retries_quota_throttling(monkeypatch):
    request = google_oauth_client.httpx.Request("GET", "https://google.test")
    responses = iter(
        [
            google_oauth_client.httpx.Response(
                429,
                headers={"Retry-After": "0"},
                request=request,
            ),
            google_oauth_client.httpx.Response(
                200,
                json={"ok": True},
                request=request,
            ),
        ]
    )
    calls = 0

    class StubClient:
        def __init__(self, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def request(self, *_args, **_kwargs):
            nonlocal calls
            calls += 1
            return next(responses)

    monkeypatch.setattr(google_oauth_client.httpx, "Client", StubClient)
    monkeypatch.setattr(google_oauth_client.time, "sleep", lambda _delay: None)

    response = google_oauth_client._request("GET", "https://google.test")
    assert response.json() == {"ok": True}
    assert calls == 2


def _connect_ga4(db_session_factory, *, property_id="987654321", account_id="123456") -> None:
    """Directly seed a connected+selected-property GA4 row (bypasses OAuth
    plumbing) for tests that only care about report-adjacent behavior."""
    with db_session_factory() as db:
        row = Integration(
            provider="ga4", display_name="Google Analytics 4",
            encrypted_refresh_token=encryption.encrypt(FAKE_REFRESH_TOKEN),
            google_account_email="owner@ish7an.example",
            ga4_account_id=account_id, ga4_property_id=property_id,
            site_domain="ish7an.kounworld.com", status="connected", enabled=True,
        )
        db.add(row)
        db.commit()


# --------------------------------------------------------------------------- #
# oauth/start — CSRF state minting
# --------------------------------------------------------------------------- #
def test_oauth_start_returns_authorize_url_with_state(client, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", "shhh-do-not-leak-me")
    admin = _admin(client)
    r = client.post("/api/integrations/ga4/oauth/start", headers=admin)
    assert r.status_code == 200, r.text
    url = r.json()["data"]["authorize_url"]
    assert url.startswith("https://accounts.google.com/o/oauth2/v2/auth?")
    assert "client_id=test-client-id" in url
    assert "state=" in url
    assert "scope=" in url
    scopes = parse_qs(urlparse(url).query)["scope"][0].split()
    assert scopes == [
        "openid",
        "email",
        "https://www.googleapis.com/auth/analytics.readonly",
    ]
    # Never leaks the client secret into the (browser-bound) authorize URL query.
    assert "shhh-do-not-leak-me" not in url


def test_oauth_start_fails_closed_when_credentials_are_missing(client, monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "")
    monkeypatch.setattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", "")
    response = client.post(
        "/api/integrations/ga4/oauth/start",
        headers=_admin(client),
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "GA4_NOT_CONFIGURED"


def test_oauth_start_is_admin_only(client):
    viewer = _viewer(client)
    r = client.post("/api/integrations/ga4/oauth/start", headers=viewer)
    assert r.status_code == 403


# --------------------------------------------------------------------------- #
# oauth/callback — CSRF state validation + token exchange
# --------------------------------------------------------------------------- #
def test_callback_rejects_missing_or_unknown_state(client):
    r = client.get("/api/integrations/ga4/oauth/callback", params={"code": "abc"}, follow_redirects=False)
    assert r.status_code in (302, 307)
    assert "ga4=error" in r.headers["location"]

    r = client.get(
        "/api/integrations/ga4/oauth/callback",
        params={"code": "abc", "state": "not-a-real-state"},
        follow_redirects=False,
    )
    assert r.status_code in (302, 307)
    assert "ga4=error&reason=ga4_invalid_state" in r.headers["location"]


def test_callback_rejects_reused_state(client, monkeypatch):
    admin = _admin(client)
    start = client.post("/api/integrations/ga4/oauth/start", headers=admin).json()["data"]["authorize_url"]
    state = start.split("state=")[1].split("&")[0]

    monkeypatch.setattr(
        "app.services.google_oauth_client.exchange_code",
        lambda code: {"access_token": "fake-access", "refresh_token": FAKE_REFRESH_TOKEN, "expires_in": 3600},
    )
    monkeypatch.setattr(
        "app.services.google_oauth_client.fetch_userinfo",
        lambda token: {"email": "owner@ish7an.example"},
    )

    r1 = client.get(
        "/api/integrations/ga4/oauth/callback", params={"code": "abc", "state": state}, follow_redirects=False
    )
    assert "ga4=connected" in r1.headers["location"]

    # Replaying the same state must fail — single-use.
    r2 = client.get(
        "/api/integrations/ga4/oauth/callback", params={"code": "abc", "state": state}, follow_redirects=False
    )
    assert "ga4=error&reason=ga4_invalid_state" in r2.headers["location"]


def test_callback_rejects_expired_state(client, db_session_factory):
    start = client.post(
        "/api/integrations/ga4/oauth/start",
        headers=_admin(client),
    ).json()["data"]["authorize_url"]
    state = parse_qs(urlparse(start).query)["state"][0]
    with db_session_factory() as db:
        oauth_state = db.execute(select(OAuthState)).scalar_one()
        oauth_state.expires_at = datetime.now(timezone.utc) - timedelta(seconds=1)
        db.commit()

    response = client.get(
        "/api/integrations/ga4/oauth/callback",
        params={"code": "abc", "state": state},
        follow_redirects=False,
    )
    assert "ga4=error&reason=ga4_state_expired" in response.headers["location"]


def test_callback_rejects_redirect_uri_changed_after_start(
    client, monkeypatch
):
    start = client.post(
        "/api/integrations/ga4/oauth/start",
        headers=_admin(client),
    ).json()["data"]["authorize_url"]
    state = parse_qs(urlparse(start).query)["state"][0]
    monkeypatch.setattr(
        settings,
        "GOOGLE_OAUTH_REDIRECT_URI",
        "http://localhost:9000/api/integrations/ga4/oauth/callback",
    )
    response = client.get(
        "/api/integrations/ga4/oauth/callback",
        params={"code": "abc", "state": state},
        follow_redirects=False,
    )
    assert (
        "ga4=error&reason=ga4_redirect_uri_mismatch"
        in response.headers["location"]
    )


def test_callback_success_stores_encrypted_token_and_needs_property_selection(
    client, db_session_factory, monkeypatch
):
    admin = _admin(client)
    start = client.post("/api/integrations/ga4/oauth/start", headers=admin).json()["data"]["authorize_url"]
    state = start.split("state=")[1].split("&")[0]

    monkeypatch.setattr(
        "app.services.google_oauth_client.exchange_code",
        lambda code: {"access_token": "fake-access", "refresh_token": FAKE_REFRESH_TOKEN, "expires_in": 3600},
    )
    monkeypatch.setattr(
        "app.services.google_oauth_client.fetch_userinfo",
        lambda token: {"email": "owner@ish7an.example"},
    )

    r = client.get(
        "/api/integrations/ga4/oauth/callback", params={"code": "abc", "state": state}, follow_redirects=False
    )
    assert "ga4=connected" in r.headers["location"]

    with db_session_factory() as db:
        row = db.execute(select(Integration).where(Integration.provider == "ga4")).scalar_one()
        assert row.status == "needs_property_selection"
        assert row.google_account_email == "owner@ish7an.example"
        # Encrypted at rest: raw column value must never equal the plaintext token.
        assert row.encrypted_refresh_token != FAKE_REFRESH_TOKEN
        assert FAKE_REFRESH_TOKEN not in row.encrypted_refresh_token
        assert encryption.decrypt(row.encrypted_refresh_token) == FAKE_REFRESH_TOKEN
        audit_payloads = [
            json.dumps(log.audit_metadata)
            for log in db.execute(
                select(AuditLog).where(AuditLog.action.like("ga4.%"))
            ).scalars()
        ]
        assert audit_payloads
        assert all(FAKE_REFRESH_TOKEN not in payload for payload in audit_payloads)

    status = client.get("/api/integrations/ga4/status", headers=admin).json()["data"]
    assert status["status"] == "needs_property_selection"
    assert status["google_account_email"] == "owner@ish7an.example"


def test_callback_without_refresh_token_is_rejected(client, monkeypatch):
    admin = _admin(client)
    start = client.post("/api/integrations/ga4/oauth/start", headers=admin).json()["data"]["authorize_url"]
    state = start.split("state=")[1].split("&")[0]

    monkeypatch.setattr(
        "app.services.google_oauth_client.exchange_code",
        lambda code: {"access_token": "fake-access", "expires_in": 3600},  # no refresh_token
    )

    r = client.get(
        "/api/integrations/ga4/oauth/callback", params={"code": "abc", "state": state}, follow_redirects=False
    )
    assert "ga4=error&reason=ga4_no_refresh_token" in r.headers["location"]


# --------------------------------------------------------------------------- #
# Property listing / selection
# --------------------------------------------------------------------------- #
_ACCOUNT_SUMMARIES = [
    {
        "account": "accounts/123456",
        "displayName": "Ish7an",
        "propertySummaries": [
            {"property": "properties/987654321", "displayName": "ish7an.kounworld.com"},
            {"property": "properties/111222333", "displayName": "Unrelated property"},
        ],
    },
]


def _data_streams_for(property_id: str):
    domains = {"987654321": "https://ish7an.kounworld.com/", "111222333": "https://example.com/"}
    return [{"webStreamData": {"defaultUri": domains.get(property_id, "https://example.com/")}}]


def test_properties_requires_connection(client):
    admin = _admin(client)
    r = client.get("/api/integrations/ga4/properties", headers=admin)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "GA4_NOT_CONNECTED"


def test_properties_lists_and_flags_ish7an_as_suggested(client, db_session_factory, monkeypatch):
    _connect_ga4(db_session_factory, property_id="", account_id="")
    with db_session_factory() as db:
        row = db.execute(select(Integration).where(Integration.provider == "ga4")).scalar_one()
        row.status = "needs_property_selection"
        row.ga4_property_id = None
        row.ga4_account_id = None
        db.commit()

    monkeypatch.setattr(
        "app.services.google_oauth_client.refresh_access_token",
        lambda refresh_token: {"access_token": "fake-access", "expires_in": 3600},
    )
    monkeypatch.setattr(
        "app.services.google_oauth_client.list_account_summaries", lambda access_token: _ACCOUNT_SUMMARIES
    )
    monkeypatch.setattr(
        "app.services.google_oauth_client.get_data_streams",
        lambda access_token, property_id: _data_streams_for(property_id),
    )

    admin = _admin(client)
    r = client.get("/api/integrations/ga4/properties", headers=admin)
    assert r.status_code == 200, r.text
    options = {o["property_id"]: o for o in r.json()["data"]}
    assert options["987654321"]["suggested"] is True
    assert options["987654321"]["site_domain"] == "ish7an.kounworld.com"
    assert options["111222333"]["suggested"] is False


def test_select_property_rejects_id_not_in_live_list(client, db_session_factory, monkeypatch):
    _connect_ga4(db_session_factory, property_id="", account_id="")
    with db_session_factory() as db:
        row = db.execute(select(Integration).where(Integration.provider == "ga4")).scalar_one()
        row.status = "needs_property_selection"
        row.ga4_property_id = None
        row.ga4_account_id = None
        db.commit()

    monkeypatch.setattr(
        "app.services.google_oauth_client.refresh_access_token",
        lambda refresh_token: {"access_token": "fake-access", "expires_in": 3600},
    )
    monkeypatch.setattr(
        "app.services.google_oauth_client.list_account_summaries", lambda access_token: _ACCOUNT_SUMMARIES
    )
    monkeypatch.setattr(
        "app.services.google_oauth_client.get_data_streams",
        lambda access_token, property_id: _data_streams_for(property_id),
    )

    admin = _admin(client)
    r = client.put(
        "/api/integrations/ga4/property",
        json={"account_id": "999999", "property_id": "000000"},
        headers=admin,
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "GA4_PROPERTY_NOT_FOUND"

    r = client.put(
        "/api/integrations/ga4/property",
        json={"account_id": "123456", "property_id": "987654321"},
        headers=admin,
    )
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["status"] == "connected"
    assert data["ga4_property_id"] == "987654321"
    assert data["site_domain"] == "ish7an.kounworld.com"


# --------------------------------------------------------------------------- #
# Access-token refresh failure
# --------------------------------------------------------------------------- #
def test_refresh_failure_marks_needs_setup_and_clears_token(client, db_session_factory, monkeypatch):
    _connect_ga4(db_session_factory)
    monkeypatch.setattr(
        "app.services.google_oauth_client.refresh_access_token",
        _raise_google_error(400, {"error": "invalid_grant"}),
    )

    admin = _admin(client)
    r = client.post("/api/integrations/ga4/test", headers=admin)
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "GA4_REFRESH_FAILED"

    with db_session_factory() as db:
        row = db.execute(select(Integration).where(Integration.provider == "ga4")).scalar_one()
        assert row.status == "needs_setup"
        assert row.encrypted_refresh_token is None
        assert row.last_error == "refresh_failed"

    # A crash-free error, not a 500 — and the connection genuinely needs reconnecting.
    status = client.get("/api/integrations/ga4/status", headers=admin).json()["data"]
    assert status["status"] == "needs_setup"


# --------------------------------------------------------------------------- #
# Test connection / disconnect
# --------------------------------------------------------------------------- #
def test_connection_test_success(client, db_session_factory, monkeypatch):
    _connect_ga4(db_session_factory)
    monkeypatch.setattr(
        "app.services.google_oauth_client.refresh_access_token",
        lambda refresh_token: {"access_token": "fake-access", "expires_in": 3600},
    )
    monkeypatch.setattr(
        "app.services.google_oauth_client.run_realtime_report",
        lambda access_token, property_id, body: {"rows": [{"metricValues": [{"value": "3"}]}]},
    )

    admin = _admin(client)
    r = client.post("/api/integrations/ga4/test", headers=admin)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["ok"] is True
    assert data["message_code"] == "connection_ok"


def test_disconnect_revokes_clears_fields_and_is_idempotent(client, db_session_factory, monkeypatch):
    _connect_ga4(db_session_factory)
    revoked_tokens = []
    monkeypatch.setattr(
        "app.services.google_oauth_client.revoke_token", lambda token: revoked_tokens.append(token)
    )

    admin = _admin(client)
    r = client.post("/api/integrations/ga4/disconnect", headers=admin)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["status"] == "not_connected"
    assert data["enabled"] is False
    assert data["google_account_email"] is None
    assert data["ga4_property_id"] is None
    assert revoked_tokens == [FAKE_REFRESH_TOKEN]

    # Idempotent: disconnecting again (nothing left to revoke) is still a success.
    r2 = client.post("/api/integrations/ga4/disconnect", headers=admin)
    assert r2.status_code == 200
    assert r2.json()["data"]["status"] == "not_connected"


def test_disconnect_is_admin_only(client, db_session_factory):
    _connect_ga4(db_session_factory)
    viewer = _viewer(client)
    r = client.post("/api/integrations/ga4/disconnect", headers=viewer)
    assert r.status_code == 403


# --------------------------------------------------------------------------- #
# Secret-free sweep: no GA4 endpoint response ever contains the raw token
# --------------------------------------------------------------------------- #
def test_no_ga4_endpoint_ever_leaks_the_refresh_token(client, db_session_factory, monkeypatch):
    _connect_ga4(db_session_factory)
    monkeypatch.setattr(
        "app.services.google_oauth_client.refresh_access_token",
        lambda refresh_token: {"access_token": "fake-access", "expires_in": 3600},
    )
    monkeypatch.setattr(
        "app.services.google_oauth_client.run_realtime_report",
        lambda access_token, property_id, body: {"rows": [{"metricValues": [{"value": "1"}]}]},
    )
    monkeypatch.setattr(
        "app.services.google_oauth_client.list_account_summaries", lambda access_token: _ACCOUNT_SUMMARIES
    )
    monkeypatch.setattr(
        "app.services.google_oauth_client.get_data_streams",
        lambda access_token, property_id: _data_streams_for(property_id),
    )
    revoked = []
    monkeypatch.setattr("app.services.google_oauth_client.revoke_token", lambda token: revoked.append(token))

    admin = _admin(client)
    responses = [
        client.get("/api/integrations", headers=admin),
        client.get("/api/integrations/ga4", headers=admin),
        client.get("/api/integrations/ga4/status", headers=admin),
        client.get("/api/integrations/ga4/properties", headers=admin),
        client.post("/api/integrations/ga4/test", headers=admin),
        client.post("/api/integrations/ga4/disconnect", headers=admin),
    ]
    for r in responses:
        body = json.dumps(r.json())
        assert FAKE_REFRESH_TOKEN not in body
        assert "encrypted_refresh_token" not in body
        assert "refresh_token" not in body
