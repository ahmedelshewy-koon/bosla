"""Robust numeric parsing (section 11).

Handles commas, currency symbols, Arabic digits, numbers stored as text,
whitespace, negatives, accounting parentheses and various decimal separators.
Returns ``None`` for empty/invalid input — callers decide whether that is an
issue, never silently coercing to zero.
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from app.core.constants import EMPTY_TOKENS
from app.utils.text import fold_digits, strip_invisible

_CURRENCY = "ر.س ريال sar $ € £ ¥ ﷼ usd sr".split()
_NUM_CLEAN = re.compile(r"[^0-9.\-]")


def is_empty_token(value: object) -> bool:
    """True when the value is one of the recognised "empty" sentinels."""
    if value is None:
        return True
    text = strip_invisible(str(value)).strip().lower()
    return text in EMPTY_TOKENS


def parse_number(value: object) -> Decimal | None:
    """Parse a possibly messy value into a ``Decimal`` or ``None``.

    ``None`` means "no usable number" — the caller raises a data-quality issue
    rather than defaulting to zero.
    """
    if value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            dec = Decimal(str(value))
            return dec if dec.is_finite() else None
        except (InvalidOperation, ValueError):
            return None

    text = strip_invisible(str(value)).strip()
    if is_empty_token(text):
        return None

    text = fold_digits(text)
    lowered = text.lower()
    for sym in _CURRENCY:
        lowered = lowered.replace(sym, "")
    text = lowered.strip()

    # Accounting negatives: (1,234.50) → -1234.50
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative = True
        text = text[1:-1]
    if text.startswith("-"):
        negative = True

    # Decide the decimal separator. If both '.' and ',' present, the last one
    # is the decimal separator and the other is a thousands separator.
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        # Comma as decimal only when it looks like one (single group, ≤2 dp).
        parts = text.split(",")
        if len(parts) == 2 and len(parts[1]) in (1, 2):
            text = text.replace(",", ".")
        else:
            text = text.replace(",", "")

    text = _NUM_CLEAN.sub("", text)
    text = text.lstrip("-")
    if text in ("", ".", "-"):
        return None

    try:
        dec = Decimal(text)
    except InvalidOperation:
        return None
    if not dec.is_finite():
        return None
    return -dec if negative else dec


def to_float(value: Decimal | None) -> float | None:
    return float(value) if value is not None else None
