"""Date parsing that preserves whether a real time-of-day was present (section 11).

Returns ``ParsedDate`` with the parsed ``datetime`` and ``has_valid_time`` — the
latter guards time-of-day analytics so we never invent "midnight" as a peak hour
for date-only sources.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time

from dateutil import parser as dtparser

from app.utils.numbers import is_empty_token
from app.utils.text import fold_digits, strip_invisible

# Excel serial date epoch (1899-12-30 accounts for the Lotus 1900 leap bug).
_EXCEL_EPOCH = datetime(1899, 12, 30)

_EXPLICIT_FORMATS = [
    ("%Y-%m-%d %H:%M:%S", True),
    ("%Y-%m-%d %H:%M", True),
    ("%Y-%m-%dT%H:%M:%S", True),
    ("%Y-%m-%dT%H:%M", True),
    ("%Y/%m/%d %H:%M:%S", True),
    ("%d/%m/%Y %H:%M:%S", True),
    ("%d/%m/%Y %H:%M", True),
    ("%m/%d/%Y %H:%M:%S", True),
    ("%Y-%m-%d", False),
    ("%Y/%m/%d", False),
    ("%d/%m/%Y", False),
    ("%d-%m-%Y", False),
    ("%m/%d/%Y", False),
    ("%d.%m.%Y", False),
]


@dataclass(slots=True)
class ParsedDate:
    value: datetime | None
    has_valid_time: bool
    original: str


def _has_time(dt: datetime) -> bool:
    return dt.time() != time(0, 0, 0)


def parse_date(raw: object) -> ParsedDate:
    original = "" if raw is None else str(raw)
    if raw is None or is_empty_token(raw):
        return ParsedDate(None, False, original)

    # Native datetime (e.g. from openpyxl / pandas).
    if isinstance(raw, datetime):
        return ParsedDate(raw, _has_time(raw), original)

    # Excel serial number (int/float or numeric-looking string).
    if isinstance(raw, (int, float)):
        return _from_serial(float(raw), original)

    text = fold_digits(strip_invisible(str(raw))).strip()
    if not text:
        return ParsedDate(None, False, original)

    # Purely numeric string within Excel's plausible serial range.
    if _looks_like_serial(text):
        return _from_serial(float(text), original)

    for fmt, has_time in _EXPLICIT_FORMATS:
        try:
            dt = datetime.strptime(text, fmt)
            return ParsedDate(dt, has_time and _has_time(dt), original)
        except ValueError:
            continue

    # Fallback: dateutil (dayfirst=True suits the region). Detect whether the
    # source string actually carried a time component.
    try:
        dt = dtparser.parse(text, dayfirst=True, fuzzy=False)
        has_time = any(sep in text for sep in (":",)) and _has_time(dt)
        return ParsedDate(dt, has_time, original)
    except (ValueError, OverflowError, TypeError):
        return ParsedDate(None, False, original)


def _looks_like_serial(text: str) -> bool:
    try:
        num = float(text)
    except ValueError:
        return False
    # Roughly 1900-01-01 .. 2100-ish
    return 1 <= num <= 80_000 and ("/" not in text and "-" not in text)


def _from_serial(serial: float, original: str) -> ParsedDate:
    try:
        dt = _EXCEL_EPOCH + _timedelta_days(serial)
    except (OverflowError, ValueError):
        return ParsedDate(None, False, original)
    has_time = serial % 1 != 0
    return ParsedDate(dt, has_time, original)


def _timedelta_days(days: float):
    from datetime import timedelta

    return timedelta(days=days)
