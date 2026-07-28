"""Auth session security: cookie flags, rotation, replay, revocation, CSRF."""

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
from app.models.refresh_session import RefreshSession
from app.models.user import User
from app.services import auth_service

COOKIE = settings.REFRESH_COOKIE_NAME


@pytest.fixture()
def client(tmp_path, monkeypatch):
    # These tests exercise session logic, not throttling — many logins happen
    # in one minute from one fake IP, which would trip the real limiter.
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    engine = create_engine(f"sqlite:///{tmp_path / 'auth.db'}")
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    def override_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    with TestSession() as db:
        db.add(User(name="U", email="user@example.com",
                    password_hash=hash_password("Passw0rd!"), role="admin", is_active=True))
        db.add(User(name="Off", email="inactive@example.com",
                    password_hash=hash_password("Passw0rd!"), role="viewer", is_active=False))
        db.commit()

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as c:
            c.session_factory = TestSession  # type: ignore[attr-defined]
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)


def _login(client, email="user@example.com", password="Passw0rd!"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_login_sets_httponly_scoped_cookie_and_no_refresh_in_body(client):
    r = _login(client)
    assert r.status_code == 200
    body = r.json()["data"]
    assert "refresh_token" not in str(body)
    assert body["tokens"]["access_token"]

    set_cookie = r.headers["set-cookie"]
    assert COOKIE in set_cookie
    assert "httponly" in set_cookie.lower()
    assert "path=/api/auth" in set_cookie.lower()
    assert "samesite=lax" in set_cookie.lower()


def test_production_cookie_is_secure(client, monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    r = _login(client)
    assert "secure" in r.headers["set-cookie"].lower()


def test_refresh_rotates_and_old_token_is_rejected(client):
    _login(client)
    old_cookie = client.cookies.get(COOKIE)

    r1 = client.post("/api/auth/refresh")
    assert r1.status_code == 200
    assert r1.json()["data"]["access_token"]
    new_cookie = client.cookies.get(COOKIE)
    assert new_cookie != old_cookie

    # Replaying the rotated (old) token must fail…
    client.cookies.set(COOKIE, old_cookie, path="/api/auth")
    r2 = client.post("/api/auth/refresh")
    assert r2.status_code == 401

    # …and revoke the whole family: the *new* token is now dead too.
    client.cookies.set(COOKIE, new_cookie, path="/api/auth")
    r3 = client.post("/api/auth/refresh")
    assert r3.status_code == 401


def test_logout_revokes_current_session(client):
    _login(client)
    cookie = client.cookies.get(COOKIE)
    r = client.post("/api/auth/logout")
    assert r.status_code == 200

    client.cookies.set(COOKIE, cookie, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401


def test_inactive_user_cannot_login_or_refresh(client):
    assert _login(client, email="inactive@example.com").status_code == 401

    # An existing session whose user is deactivated afterwards must die too.
    _login(client)
    with client.session_factory() as db:
        user = db.execute(select(User).where(User.email == "user@example.com")).scalar_one()
        user.is_active = False
        db.commit()
    assert client.post("/api/auth/refresh").status_code == 401


def test_login_error_does_not_reveal_email_existence(client):
    wrong_email = _login(client, email="ghost@example.com").json()["error"]
    wrong_password = _login(client, password="nope").json()["error"]
    assert wrong_email["message_en"] == wrong_password["message_en"]
    assert wrong_email["message_ar"] == wrong_password["message_ar"]


def test_csrf_rejects_foreign_origin(client):
    _login(client)
    r = client.post("/api/auth/refresh", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "CSRF_ORIGIN_REJECTED"


def test_csrf_allows_configured_origin(client, monkeypatch):
    monkeypatch.setattr(settings, "BACKEND_CORS_ORIGINS", ["http://localhost:5173"])
    _login(client)
    r = client.post("/api/auth/refresh", headers={"Origin": "http://localhost:5173"})
    assert r.status_code == 200


def test_revoke_all_for_user_kills_every_session(client):
    _login(client)
    _login(client)
    with client.session_factory() as db:
        user = db.execute(select(User).where(User.email == "user@example.com")).scalar_one()
        revoked = auth_service.revoke_all_for_user(db, user.id, reason="password_reset")
        assert revoked >= 2
        live = db.execute(
            select(RefreshSession).where(
                RefreshSession.user_id == user.id, RefreshSession.revoked_at.is_(None)
            )
        ).scalars().all()
        assert live == []
    assert client.post("/api/auth/refresh").status_code == 401


def test_only_hashes_stored_never_raw_tokens(client):
    r = _login(client)
    raw = client.cookies.get(COOKIE)
    assert r.status_code == 200 and raw
    with client.session_factory() as db:
        rows = db.execute(select(RefreshSession)).scalars().all()
        assert rows
        for row in rows:
            assert row.token_hash != raw
            assert raw not in row.token_hash
            assert len(row.token_hash) == 64  # sha256 hex


def test_security_headers_present(client):
    r = client.get("/api/health")
    assert r.headers["X-Content-Type-Options"] == "nosniff"
    assert "frame-ancestors 'none'" in r.headers["Content-Security-Policy"]
    assert r.headers["Referrer-Policy"] == "no-referrer"
