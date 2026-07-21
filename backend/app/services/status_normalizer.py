"""Order-status normalization using the configurable mapping table (section 15)."""

from __future__ import annotations

from app.core.constants import DEFAULT_STATUS_MAP, OrderStatus
from app.utils.numbers import is_empty_token
from app.utils.text import normalize_arabic, strip_invisible


def _key(value: str) -> str:
    return normalize_arabic(strip_invisible(str(value)).strip().lower())


# Pre-normalize the default map keys for tolerant matching.
_DEFAULT_NORMALIZED = {_key(k): v for k, v in DEFAULT_STATUS_MAP.items()}


def normalize_status(
    raw: object, status_map: dict[str, str] | None = None
) -> str:
    """Return one of the canonical ``OrderStatus`` values.

    ``status_map`` (from the DB status_mappings table) takes precedence over the
    built-in defaults. Any unmapped, non-empty value → ``UNKNOWN``.
    """
    if raw is None or is_empty_token(raw):
        return OrderStatus.UNKNOWN.value

    key = _key(raw)
    if status_map:
        # Callers pass raw original values as keys; normalize them here too.
        for original, normalized in status_map.items():
            if _key(original) == key:
                return normalized
    return _DEFAULT_NORMALIZED.get(key, OrderStatus.UNKNOWN.value)
