"""Phase 7 — request correlation: request-id validation/propagation and
trusted-proxy IP resolution + masking."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.core.config import settings
from app.core.request_security import client_ip, is_safe_request_id, mask_ip
from app.main import app


# --------------------------------------------------------------------------- #
# Request-id format validation
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("value", [
    "abc123", "ABC-123_xyz", "a" * 64, None,
])
def test_safe_request_ids_accepted(value):
    if value is None:
        assert is_safe_request_id(value) is False  # None is never "safe" — a fresh id is minted instead
    else:
        assert is_safe_request_id(value) is True


@pytest.mark.parametrize("value", [
    "", "a" * 65, "has spaces", "has\nnewline", "has;semi", "<script>", "a/b", "a\x00b",
])
def test_malformed_request_ids_rejected(value):
    assert is_safe_request_id(value) is False


def test_response_always_carries_a_request_id_header():
    client = TestClient(app)
    r = client.get("/api/health")
    assert "X-Request-ID" in r.headers
    assert is_safe_request_id(r.headers["X-Request-ID"])


def test_untrusted_client_request_id_is_replaced_when_no_trusted_proxy(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 0)
    client = TestClient(app)
    r = client.get("/api/health", headers={"X-Request-ID": "client-supplied-id"})
    # Not behind a trusted proxy: the client's id is never trusted, even if
    # well-formed — a fresh id is always minted.
    assert r.headers["X-Request-ID"] != "client-supplied-id"


def test_malformed_request_id_replaced_even_behind_trusted_proxy(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 1)
    client = TestClient(app)
    r = client.get("/api/health", headers={"X-Request-ID": "bad id; drop table"})
    assert r.headers["X-Request-ID"] != "bad id; drop table"
    assert is_safe_request_id(r.headers["X-Request-ID"])


def test_wellformed_request_id_preserved_behind_trusted_proxy(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 1)
    client = TestClient(app)
    r = client.get("/api/health", headers={"X-Request-ID": "trace-abc-123"})
    assert r.headers["X-Request-ID"] == "trace-abc-123"


# --------------------------------------------------------------------------- #
# IP resolution: direct, trusted proxy, untrusted forwarding
# --------------------------------------------------------------------------- #
def _fake_request(peer: str, headers: dict[str, str] | None = None) -> Request:
    scope = {
        "type": "http", "client": (peer, 12345), "headers": [
            (k.lower().encode(), v.encode()) for k, v in (headers or {}).items()
        ],
    }
    return Request(scope)


def test_direct_ip_used_when_no_trusted_proxy(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 0)
    req = _fake_request("203.0.113.5", {"x-forwarded-for": "9.9.9.9"})
    assert client_ip(req) == "203.0.113.5"  # forged XFF ignored entirely


def test_trusted_proxy_forwarding_honored(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 1)
    req = _fake_request("10.0.0.1", {"x-forwarded-for": "203.0.113.5"})
    assert client_ip(req) == "203.0.113.5"


def test_trusted_proxy_multi_hop_takes_nth_from_last(monkeypatch):
    monkeypatch.setattr(settings, "TRUSTED_PROXY_COUNT", 2)
    req = _fake_request("10.0.0.1", {"x-forwarded-for": "203.0.113.5, 10.1.1.1, 10.1.1.2"})
    # 2 trusted proxies -> take the 2nd-from-last entry (the one seen by our
    # outermost trusted proxy).
    assert client_ip(req) == "10.1.1.1"


# --------------------------------------------------------------------------- #
# IP masking
# --------------------------------------------------------------------------- #
def test_mask_ipv4_zeroes_last_octet():
    assert mask_ip("203.0.113.42") == "203.0.113.0"


def test_mask_ipv6_keeps_first_two_hextets():
    masked = mask_ip("2001:db8:1234:5678::1")
    assert masked.startswith("2001:db8")
    assert "5678" not in masked


def test_mask_none_passthrough():
    assert mask_ip(None) is None
