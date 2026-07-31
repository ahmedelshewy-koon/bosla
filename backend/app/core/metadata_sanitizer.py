"""Centralized, recursive audit-metadata sanitizer (Phase 7, section 6).

Runs before any metadata is written to the database — sanitization at display
time only would leave secrets sitting in the audit_logs/security_alerts
tables forever. Never raises: any input, however malformed or circular, comes
out as a bounded, JSON-serializable structure.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import Enum

REDACTED = "[REDACTED]"

# Case-insensitive substring match against dict keys.
SENSITIVE_KEY_MARKERS: tuple[str, ...] = (
    "password", "token", "secret", "authorization", "cookie", "api_key",
    "apikey", "credential", "smtp_password", "database_url", "private_key",
    "client_secret",
)

MAX_DEPTH = 6
MAX_ITEMS = 50  # per dict/list at each level
MAX_STRING_LENGTH = 2000
MAX_TOTAL_ITEMS = 500  # across the whole structure, guards deep/wide payloads


def _is_sensitive_key(key: object) -> bool:
    if not isinstance(key, str):
        return False
    lowered = key.lower()
    return any(marker in lowered for marker in SENSITIVE_KEY_MARKERS)


def _truncate(value: str) -> str:
    if len(value) > MAX_STRING_LENGTH:
        return value[:MAX_STRING_LENGTH] + f"...[truncated {len(value) - MAX_STRING_LENGTH} chars]"
    return value


class _Budget:
    """Shared mutable counter so total item count is bounded across the
    whole structure, not just per-level."""

    def __init__(self) -> None:
        self.remaining = MAX_TOTAL_ITEMS


def _sanitize(value: object, *, depth: int, seen: set[int], budget: _Budget) -> object:
    if depth > MAX_DEPTH:
        return "[MAX_DEPTH_EXCEEDED]"
    if budget.remaining <= 0:
        return "[TRUNCATED]"

    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        budget.remaining -= 1
        return _truncate(value)
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Enum):
        return _sanitize(value.value, depth=depth, seen=seen, budget=budget)

    if isinstance(value, dict):
        obj_id = id(value)
        if obj_id in seen:
            return "[CIRCULAR]"
        seen = seen | {obj_id}
        result: dict[str, object] = {}
        for i, (key, val) in enumerate(value.items()):
            if i >= MAX_ITEMS or budget.remaining <= 0:
                result["__truncated__"] = True
                break
            budget.remaining -= 1
            safe_key = _truncate(str(key)) if not isinstance(key, str) else key
            if _is_sensitive_key(key):
                result[safe_key] = REDACTED
            else:
                result[safe_key] = _sanitize(val, depth=depth + 1, seen=seen, budget=budget)
        return result

    if isinstance(value, (list, tuple, set, frozenset)):
        obj_id = id(value)
        if obj_id in seen:
            return "[CIRCULAR]"
        seen = seen | {obj_id}
        out: list[object] = []
        for i, item in enumerate(value):
            if i >= MAX_ITEMS or budget.remaining <= 0:
                out.append("[TRUNCATED]")
                break
            budget.remaining -= 1
            out.append(_sanitize(item, depth=depth + 1, seen=seen, budget=budget))
        return out

    if isinstance(value, bytes):
        return f"[BYTES len={len(value)}]"

    # Unserializable / unknown object types (custom classes, file handles,
    # etc.) — never crash, never leak repr() internals beyond a bounded str().
    try:
        text = str(value)
    except Exception:  # noqa: BLE001 - defensive, value's __str__ may itself raise
        return "[UNSERIALIZABLE]"
    budget.remaining -= 1
    return _truncate(text)


def sanitize_metadata(metadata: object) -> dict | None:
    """Sanitize a metadata payload for safe, immutable persistence.

    Always returns a JSON-serializable ``dict`` (or ``None`` if ``metadata``
    is falsy/None). Non-dict top-level input is wrapped under ``"value"`` so
    the return type stays a stable dict shape for callers/columns.
    """
    if not metadata:
        return None
    budget = _Budget()
    sanitized = _sanitize(metadata, depth=0, seen=set(), budget=budget)
    if isinstance(sanitized, dict):
        return sanitized
    return {"value": sanitized}
