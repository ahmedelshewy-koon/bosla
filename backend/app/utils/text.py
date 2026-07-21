"""Text normalization helpers (Arabic/English digit folding, cleanup)."""

from __future__ import annotations

import re
import unicodedata

# Arabic-Indic (٠-٩) and Extended Arabic-Indic (۰-۹) → ASCII digits.
_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")

# Invisible / zero-width / directional marks that corrupt matching.
_INVISIBLE = dict.fromkeys(
    map(ord, ["​", "‌", "‍", "‎", "‏", "‪",
              "‫", "‬", "‭", "‮", "﻿", "\xa0"]),
    None,
)
# Map NBSP explicitly to a normal space rather than removing it.
_INVISIBLE[0xA0] = " "


def fold_digits(value: str) -> str:
    """Convert Arabic-Indic digits to ASCII digits."""
    return value.translate(_ARABIC_DIGITS)


def strip_invisible(value: str) -> str:
    """Remove zero-width and directional control characters."""
    return value.translate(_INVISIBLE)


def normalize_arabic(value: str) -> str:
    """Light Arabic normalization for fuzzy matching (alef/hamza/taa/yaa)."""
    value = strip_invisible(value)
    value = re.sub("[إأآا]", "ا", value)
    value = value.replace("ى", "ي").replace("ة", "ه")
    value = re.sub("[ًٌٍَُِّْ]", "", value)  # remove tashkeel
    return value


def normalize_column_name(name: str) -> str:
    """Normalize a source column header (section 7).

    lowercase → trim → spaces/hyphens to underscores → collapse underscores →
    strip invisible chars → fold Arabic digits.
    """
    if name is None:
        return ""
    text = str(name)
    text = strip_invisible(text)
    text = fold_digits(text)
    text = text.strip().lower()
    text = re.sub(r"[\s\-]+", "_", text)
    text = re.sub(r"_+", "_", text)
    return text.strip("_")


def slugify_ascii(value: str) -> str:
    """Best-effort ASCII slug (used for product/vendor URL keys)."""
    value = strip_invisible(str(value)).strip().lower()
    ascii_value = (
        unicodedata.normalize("NFKD", value)
        .encode("ascii", "ignore")
        .decode("ascii")
    )
    ascii_value = re.sub(r"[^a-z0-9]+", "-", ascii_value).strip("-")
    return ascii_value or "item"
