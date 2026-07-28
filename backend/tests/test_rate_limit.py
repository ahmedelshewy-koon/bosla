"""Distributed rate limiting (Track B) with a deterministic fakeredis backend."""

from __future__ import annotations

import fakeredis
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core import rate_limit as rl
from app.core.config import settings
from app.core.exceptions import RateLimitError, ServiceUnavailableError
from app.core.security import hash_password
from app.database.session import Base, get_db
from app.main import app
from app.models.user import User


class _FakeRedisBackend:
    """Same INCR+EXPIRE windowing as the real backend, on a FakeServer."""

    def __init__(self, server: fakeredis.FakeServer) -> None:
        self._client = fakeredis.FakeRedis(server=server)

    def incr_window(self, key: str, window: int) -> int:
        import time

        bucket = f"{key}:{int(time.time() // window)}"
        pipe = self._client.pipeline()
        pipe.incr(bucket)
        pipe.expire(bucket, window * 2)
        count, _ = pipe.execute()
        return int(count)


@pytest.fixture()
def fake_server():
    return fakeredis.FakeServer()


@pytest.fixture()
def limiter(fake_server):
    limiter = rl.RateLimiter(_FakeRedisBackend(fake_server))
    rl.set_limiter(limiter)
    yield limiter
    rl.set_limiter(None)


@pytest.fixture()
def client(tmp_path, limiter):
    engine = create_engine(f"sqlite:///{tmp_path / 'rl.db'}")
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
        db.commit()

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_login_limit_returns_429_with_retry_after(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_LOGIN_PER_MINUTE", 3)
    for _ in range(3):
        client.post("/api/auth/login", json={"email": "user@example.com", "password": "bad"})
    r = client.post("/api/auth/login", json={"email": "user@example.com", "password": "bad"})
    assert r.status_code == 429
    assert r.json()["error"]["code"] == "RATE_LIMITED"
    assert r.json()["error"]["message_ar"]
    assert int(r.headers["Retry-After"]) >= 1


def test_export_limit_applies_to_authenticated_user(client, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_EXPORT_PER_MINUTE", 2)
    login = client.post("/api/auth/login",
                        json={"email": "user@example.com", "password": "Passw0rd!"})
    token = login.json()["data"]["tokens"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    for _ in range(2):
        assert client.post("/api/exports/vendors/excel", headers=headers).status_code == 200
    r = client.post("/api/exports/vendors/excel", headers=headers)
    assert r.status_code == 429
    assert r.headers["Retry-After"]


def test_limits_shared_across_two_workers(fake_server):
    """Two limiter instances on one FakeServer emulate two app workers."""
    worker_a = rl.RateLimiter(_FakeRedisBackend(fake_server))
    worker_b = rl.RateLimiter(_FakeRedisBackend(fake_server))
    # 5 hits on A + the 6th on B must trip a limit of 5 — shared state.
    for _ in range(5):
        worker_a.check("login:ip", "1.2.3.4", limit=5, window=60)
    with pytest.raises(RateLimitError):
        worker_b.check("login:ip", "1.2.3.4", limit=5, window=60)


def test_keys_never_contain_plain_email():
    subject = rl.hash_identifier("Someone@Example.COM")
    assert "someone" not in subject.lower() or "@" not in subject
    assert len(subject) == 16
    # Normalization: same identity regardless of case/spacing.
    assert subject == rl.hash_identifier("  someone@example.com ")


def test_redis_outage_fails_closed_by_default(monkeypatch):
    class _DeadBackend:
        def incr_window(self, key, window):
            raise ConnectionError("redis down")

    limiter = rl.RateLimiter(_DeadBackend())
    monkeypatch.setattr(settings, "RATE_LIMIT_FAIL_OPEN", False)
    with pytest.raises(ServiceUnavailableError):
        limiter.check("login:ip", "1.2.3.4", limit=5)

    monkeypatch.setattr(settings, "RATE_LIMIT_FAIL_OPEN", True)
    limiter.check("login:ip", "1.2.3.4", limit=5)  # allowed through


def test_production_requires_redis_url(monkeypatch):
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    monkeypatch.setattr(settings, "REDIS_URL", None)
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", True)
    import importlib

    import app.main as main_module

    with pytest.raises(RuntimeError, match="REDIS_URL is required"):
        importlib.reload(main_module)
    # Restore module state for other tests.
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    importlib.reload(main_module)


def test_redis_keys_expire(fake_server):
    backend = _FakeRedisBackend(fake_server)
    backend.incr_window("rl:test:subject", 60)
    keys = backend._client.keys("rl:test:*")
    assert keys
    for k in keys:
        ttl = backend._client.ttl(k)
        assert 0 < ttl <= 120
