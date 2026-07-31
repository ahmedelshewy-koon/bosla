"""Request-level security helpers: client IP resolution and CSRF origin checks.

CSRF design (documented for Track A3):
The only cookie-authenticated endpoints are the auth ones (refresh/logout/
logout-all) — everything else uses the Bearer access token, which browsers
never attach automatically, so CSRF does not apply there. For the cookie
endpoints we use two independent layers:

1. ``SameSite`` on the refresh cookie (``lax`` by default): modern browsers do
   not attach the cookie to cross-site POSTs at all.
2. Strict Origin/Referer validation (this module): when a browser sends an
   ``Origin`` (all fetch/XHR POSTs do), it must match the configured origin
   allowlist; otherwise ``Referer`` is checked; requests with neither header
   (curl, server-to-server, tests) carry no ambient browser credentials to
   abuse and are allowed through.
"""

from __future__ import annotations

import re
from urllib.parse import urlsplit

from fastapi import Request

from app.core.config import settings
from app.core.exceptions import ForbiddenError

# Client-supplied X-Request-ID: letters, digits, hyphen, underscore only —
# matches how we mint our own (uuid4 hex) and every common proxy/tracer
# convention, while rejecting anything that could smuggle control characters,
# newlines, or SQL/log-injection payloads into a "safe" identifier.
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def is_safe_request_id(value: str | None) -> bool:
    return bool(value) and bool(_REQUEST_ID_RE.match(value))


def client_ip(request: Request) -> str:
    """Resolve the real client IP with explicit proxy trust.

    ``TRUSTED_PROXY_COUNT = 0`` trusts only the socket peer and ignores
    ``X-Forwarded-For`` entirely (a client can always fabricate that header).
    With N trusted proxies, the Nth-from-last XFF entry is the address our
    outermost trusted proxy saw.
    """
    peer = request.client.host if request.client else "unknown"
    n = settings.TRUSTED_PROXY_COUNT
    if n <= 0:
        return peer
    forwarded = request.headers.get("x-forwarded-for", "")
    if not forwarded:
        return peer
    chain = [p.strip() for p in forwarded.split(",") if p.strip()]
    if len(chain) >= n:
        return chain[-n]
    return chain[0] if chain else peer


def mask_ip(ip: str | None) -> str | None:
    """Mask a client IP for display to lower-privilege viewers (section 7).

    IPv4: zero the last octet (``203.0.113.42`` -> ``203.0.113.0``).
    IPv6: keep the first two hextets, zero the rest.
    Unknown/unparseable values pass through unchanged (nothing to mask).
    """
    if not ip:
        return ip
    if ":" in ip:
        hextets = [p for p in ip.split(":") if p][:2]
        return ":".join(hextets) + "::" if hextets else ip
    parts = ip.split(".")
    if len(parts) == 4 and all(p.isdigit() for p in parts):
        return ".".join(parts[:3] + ["0"])
    return ip


def _origin_of(value: str) -> str:
    parts = urlsplit(value)
    if not parts.scheme or not parts.netloc:
        return ""
    return f"{parts.scheme}://{parts.netloc}".lower()


def enforce_browser_origin(request: Request) -> None:
    """CSRF guard for cookie-authenticated endpoints (FastAPI dependency)."""
    allowed = {o.lower().rstrip("/") for o in settings.BACKEND_CORS_ORIGINS}

    origin = request.headers.get("origin")
    if origin:
        if _origin_of(origin) not in allowed:
            raise ForbiddenError(
                "مصدر الطلب غير مسموح.", "Request origin is not allowed.",
                code="CSRF_ORIGIN_REJECTED",
            )
        return

    referer = request.headers.get("referer")
    if referer:
        if _origin_of(referer) not in allowed:
            raise ForbiddenError(
                "مصدر الطلب غير مسموح.", "Request origin is not allowed.",
                code="CSRF_ORIGIN_REJECTED",
            )
        return
    # No Origin and no Referer: not a browser-ambient request (curl/tests/
    # server-to-server). Nothing to CSRF-protect against.
