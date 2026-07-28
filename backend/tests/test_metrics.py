"""Track G: cross-worker metrics — exposition + privacy/cardinality invariants.

The critical assertions are negative: identifiers (ids, emails, IPs, raw paths)
must never appear as metric label values, or the series count explodes and PII
leaks into the monitoring system.
"""

from __future__ import annotations

import re
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core import metrics
from app.core.config import settings
from app.database.session import Base, get_db
from app.main import app

# Label KEYS that would indicate a high-cardinality or sensitive dimension.
FORBIDDEN_LABEL_KEYS = {
    "user_id", "user", "email", "ip", "ip_address", "request_id", "rid",
    "import_id", "job_id", "id", "path", "url", "public_id", "token",
}
# Concrete label VALUES that must never appear anywhere in the exposition.
_LABELS_RE = re.compile(r"\{([^}]*)\}")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    engine = create_engine(f"sqlite:///{tmp_path / 'm.db'}")
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    def override_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def _scrape(client: TestClient) -> str:
    resp = client.get("/api/health/metrics")
    assert resp.status_code == 200
    assert "text/plain" in resp.headers["content-type"]
    return resp.text


def _label_keys(exposition: str) -> set[str]:
    keys: set[str] = set()
    for blob in _LABELS_RE.findall(exposition):
        for pair in blob.split(","):
            if "=" in pair:
                keys.add(pair.split("=", 1)[0].strip())
    return keys


def test_exposition_is_prometheus_text(client):
    body = _scrape(client)
    # Core metric families are present.
    for name in (
        "bosla_http_requests_total",
        "bosla_http_request_duration_seconds",
        "bosla_login_attempts_total",
        "bosla_jobs_total",
        "bosla_ready",
    ):
        assert name in body


def test_route_label_is_templated_not_concrete(client):
    """A path with an identifier must be recorded as its template."""
    concrete = uuid.uuid4().hex
    # Unauthenticated → 401, but the request still flows through the metrics
    # middleware and records the *templated* route.
    client.get(f"/api/jobs/{concrete}")
    body = _scrape(client)
    assert concrete not in body, "concrete job id leaked into a metric label"
    assert 'route="/api/jobs/{public_id}"' in body


def test_no_forbidden_label_keys(client):
    # Exercise several endpoints to populate labels.
    client.get(f"/api/imports/{uuid.uuid4().int % 10_000_000}")
    client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "x"})
    client.get("/api/health/ready")
    keys = _label_keys(_scrape(client))
    leaked = keys & FORBIDDEN_LABEL_KEYS
    assert not leaked, f"forbidden label keys present: {leaked}"


def test_login_metric_carries_no_email_or_ip(client):
    email = f"leak-{uuid.uuid4().hex}@example.com"
    client.post("/api/auth/login", json={"email": email, "password": "wrong"})
    body = _scrape(client)
    assert email not in body
    # login_attempts_total is labelled only by result.
    login_lines = [ln for ln in body.splitlines()
                   if ln.startswith("bosla_login_attempts_total{")]
    assert login_lines, "login metric not recorded"
    for ln in login_lines:
        labels = _LABELS_RE.search(ln).group(1)
        assert "result=" in labels
        assert "email" not in labels and "ip" not in labels


def test_recording_helpers_increment(client):
    metrics.record_job("export", "completed", 1.23)
    metrics.record_rate_limit_rejection("login:ip")
    metrics.record_refresh_replay()
    body = _scrape(client)
    assert 'bosla_jobs_total{status="completed",type="export"}' in body \
        or 'bosla_jobs_total{type="export",status="completed"}' in body
    assert 'bosla_exports_total{result="completed"}' in body
    assert 'bosla_rate_limit_rejections_total{scope="login:ip"}' in body
    assert "bosla_refresh_replay_total" in body
