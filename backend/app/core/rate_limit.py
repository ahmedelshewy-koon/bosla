"""Distributed rate limiting backed by Redis (Track B).

Fixed-window counters via ``INCR`` + ``EXPIRE`` — atomic per key, shared by
every worker/instance pointing at the same Redis, and self-expiring (no
unbounded key growth). Window keys look like ``rl:<scope>:<subject>:<epoch
window index>`` where *subject* never contains raw personal data: emails are
HMAC-hashed with the app secret before entering a key.

Behavior without Redis:
- production + rate limiting enabled + no ``REDIS_URL`` → the app **refuses to
  start** (see ``app.main``): a silent in-memory fallback would be an
  ineffective limiter behind multiple workers.
- development without ``REDIS_URL`` → in-process fallback limiter with a
  startup warning (single-worker dev only).
- Redis configured but unreachable at request time → ``RATE_LIMIT_FAIL_OPEN``
  decides: ``False`` (default) returns a bilingual 503, ``True`` lets the
  request through.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time

from fastapi import Depends, Request

from app.core import metrics
from app.core.config import settings
from app.core.exceptions import RateLimitError, ServiceUnavailableError
from app.core.request_security import client_ip

logger = logging.getLogger("bosla.rate_limit")


def hash_identifier(value: str) -> str:
    """Stable, non-reversible key component for emails/usernames."""
    digest = hmac.new(settings.SECRET_KEY.encode(), value.strip().lower().encode(),
                      hashlib.sha256).hexdigest()
    return digest[:16]


class _MemoryBackend:
    """Single-process fallback for development and unit tests."""

    def __init__(self) -> None:
        self._counts: dict[str, int] = {}

    def incr_window(self, key: str, window: int) -> int:
        bucket = f"{key}:{int(time.time() // window)}"
        self._counts[bucket] = self._counts.get(bucket, 0) + 1
        # Opportunistic cleanup keeps the dict bounded in long dev sessions.
        if len(self._counts) > 4096:
            now_idx = int(time.time() // window)
            self._counts = {
                k: v for k, v in self._counts.items()
                if k.rsplit(":", 1)[-1] >= str(now_idx - 1)
            }
        return self._counts[bucket]


class _RedisBackend:
    def __init__(self, url: str) -> None:
        import redis  # local import: optional dependency in dev

        self._client = redis.Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2)

    def incr_window(self, key: str, window: int) -> int:
        bucket = f"{key}:{int(time.time() // window)}"
        pipe = self._client.pipeline()
        pipe.incr(bucket)
        # Two windows of TTL: generous, still guarantees expiry.
        pipe.expire(bucket, window * 2)
        count, _ = pipe.execute()
        return int(count)


class RateLimiter:
    def __init__(self, backend) -> None:
        self.backend = backend

    def check(self, scope: str, subject: str, limit: int, window: int = 60) -> None:
        """Raise ``RateLimitError`` when subject exceeded limit for scope."""
        if not settings.RATE_LIMIT_ENABLED or limit <= 0:
            return
        key = f"rl:{scope}:{subject}"
        try:
            count = self.backend.incr_window(key, window)
        except Exception:  # Redis unreachable
            logger.warning("rate-limit backend unavailable (scope=%s)", scope)
            if settings.RATE_LIMIT_FAIL_OPEN:
                return
            raise ServiceUnavailableError(
                "الخدمة مشغولة حاليًا. حاول مجددًا بعد قليل.",
                "Service temporarily unavailable. Try again shortly.",
            ) from None
        if count > limit:
            metrics.record_rate_limit_rejection(scope)
            logger.info(
                "rate limit exceeded", extra={"extra_fields": {"scope": scope, "limit": limit}}
            )
            retry_after = window - int(time.time()) % window
            raise RateLimitError(retry_after)


_limiter: RateLimiter | None = None


def get_limiter() -> RateLimiter:
    global _limiter
    if _limiter is None:
        if settings.REDIS_URL:
            _limiter = RateLimiter(_RedisBackend(settings.REDIS_URL))
        else:
            logger.warning(
                "REDIS_URL not set — using in-process rate limiter "
                "(development only; not shared across workers)."
            )
            _limiter = RateLimiter(_MemoryBackend())
    return _limiter


def set_limiter(limiter: RateLimiter | None) -> None:
    """Test hook: inject a fakeredis-backed limiter."""
    global _limiter
    _limiter = limiter


# --------------------------------------------------------------------------- #
# FastAPI dependencies
# --------------------------------------------------------------------------- #
def ip_rate_limit(scope: str, limit_attr: str, window: int = 60):
    """Limit by client IP only (pre-auth endpoints like refresh)."""

    def dep(request: Request) -> None:
        limit = getattr(settings, limit_attr)
        get_limiter().check(scope, client_ip(request), limit, window)

    return dep


def login_rate_limit(limit_attr: str = "RATE_LIMIT_LOGIN_PER_MINUTE", window: int = 60):
    """Login: keyed by IP *and* by hashed identifier (never a plain email)."""

    async def dep(request: Request) -> None:
        limit = getattr(settings, limit_attr)
        limiter = get_limiter()
        limiter.check("login:ip", client_ip(request), limit, window)
        try:
            body = await request.json()
            email = str(body.get("email", ""))
        except Exception:
            email = ""
        if email:
            limiter.check("login:id", hash_identifier(email), limit, window)

    return dep


def user_rate_limit(scope: str, limit_attr: str, window: int = 60):
    """Authenticated endpoints: keyed by user id + IP."""
    from app.api.deps import get_current_user  # avoid import cycle
    from app.models.user import User

    def dep(request: Request, user: User = Depends(get_current_user)) -> None:
        limit = getattr(settings, limit_attr)
        get_limiter().check(scope, f"{user.id}:{client_ip(request)}", limit, window)

    return dep
