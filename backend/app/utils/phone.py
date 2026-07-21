"""Saudi phone normalization (section 12)."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.utils.numbers import is_empty_token
from app.utils.text import fold_digits, strip_invisible


@dataclass(slots=True)
class NormalizedPhone:
    original: str
    normalized: str | None  # digits-only canonical form, e.g. 9665XXXXXXXX
    display: str | None      # +9665XXXXXXXX when Saudi, else the cleaned form


def normalize_phone(raw: object) -> NormalizedPhone:
    original = "" if raw is None else str(raw)
    if raw is None or is_empty_token(raw):
        return NormalizedPhone(original, None, None)

    text = fold_digits(strip_invisible(str(raw)))
    # Remove spaces, dashes, parentheses; keep a leading + only to interpret it.
    plus = text.strip().startswith("+") or "00" == text.strip()[:2]
    digits = re.sub(r"[^\d]", "", text)
    if not digits:
        return NormalizedPhone(original, None, None)

    # Drop international 00 prefix.
    if digits.startswith("00"):
        digits = digits[2:]

    # Local Saudi mobile 05XXXXXXXX → 9665XXXXXXXX
    if digits.startswith("05") and len(digits) == 10:
        digits = "966" + digits[1:]
    elif digits.startswith("5") and len(digits) == 9:
        digits = "966" + digits
    elif digits.startswith("966"):
        digits = digits
    elif plus:
        digits = digits  # already international, keep as-is

    if digits.startswith("9665") and len(digits) == 12:
        return NormalizedPhone(original, digits, f"+{digits}")
    return NormalizedPhone(original, digits, f"+{digits}" if plus else digits)
