"""Derive the customer's country from a normalized phone number (section 12).

``normalize_phone`` produces an international digits-only form (e.g. ``9665XXXXXXXX``
for Saudi, ``9715XXXXXXXX`` for the UAE, ``201XXXXXXXXX`` for Egypt). Here we map
that leading calling code to a country using longest-prefix matching, so the
per-country purchasing analytics can group orders by the buyer's country.

Local numbers with no country code default to Saudi inside ``normalize_phone``
(they become ``966…``), so they are attributed to Saudi Arabia; genuinely
unattributable numbers fall back to :data:`UNKNOWN_COUNTRY`.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Country:
    code: str        # ISO 3166-1 alpha-2 (``XX`` when unknown)
    name_ar: str
    name_en: str
    dial_code: str   # calling code without ``+`` (empty when unknown)
    flag: str        # emoji flag


UNKNOWN_COUNTRY = Country(
    code="XX", name_ar="غير معروف", name_en="Unknown", dial_code="", flag="🏳️"
)

# Curated calling-code → country table. Gulf + wider Arab region first (the
# platform's primary market), then the most common international origins.
# Order does not matter — lookup is by longest matching prefix.
_COUNTRIES: tuple[Country, ...] = (
    # --- Gulf / Arabian Peninsula ---
    Country("SA", "السعودية", "Saudi Arabia", "966", "🇸🇦"),
    Country("AE", "الإمارات", "United Arab Emirates", "971", "🇦🇪"),
    Country("KW", "الكويت", "Kuwait", "965", "🇰🇼"),
    Country("QA", "قطر", "Qatar", "974", "🇶🇦"),
    Country("BH", "البحرين", "Bahrain", "973", "🇧🇭"),
    Country("OM", "عُمان", "Oman", "968", "🇴🇲"),
    Country("YE", "اليمن", "Yemen", "967", "🇾🇪"),
    # --- Levant / Iraq ---
    Country("JO", "الأردن", "Jordan", "962", "🇯🇴"),
    Country("LB", "لبنان", "Lebanon", "961", "🇱🇧"),
    Country("SY", "سوريا", "Syria", "963", "🇸🇾"),
    Country("IQ", "العراق", "Iraq", "964", "🇮🇶"),
    Country("PS", "فلسطين", "Palestine", "970", "🇵🇸"),
    # --- North Africa ---
    Country("EG", "مصر", "Egypt", "20", "🇪🇬"),
    Country("SD", "السودان", "Sudan", "249", "🇸🇩"),
    Country("LY", "ليبيا", "Libya", "218", "🇱🇾"),
    Country("TN", "تونس", "Tunisia", "216", "🇹🇳"),
    Country("DZ", "الجزائر", "Algeria", "213", "🇩🇿"),
    Country("MA", "المغرب", "Morocco", "212", "🇲🇦"),
    Country("MR", "موريتانيا", "Mauritania", "222", "🇲🇷"),
    # --- Other frequent origins ---
    Country("TR", "تركيا", "Türkiye", "90", "🇹🇷"),
    Country("PK", "باكستان", "Pakistan", "92", "🇵🇰"),
    Country("IN", "الهند", "India", "91", "🇮🇳"),
    Country("BD", "بنغلاديش", "Bangladesh", "880", "🇧🇩"),
    Country("PH", "الفلبين", "Philippines", "63", "🇵🇭"),
    Country("ID", "إندونيسيا", "Indonesia", "62", "🇮🇩"),
    Country("GB", "المملكة المتحدة", "United Kingdom", "44", "🇬🇧"),
    Country("US", "الولايات المتحدة", "United States", "1", "🇺🇸"),
)

# Index by dial code for O(1) prefix probes.
_BY_DIAL: dict[str, Country] = {c.dial_code: c for c in _COUNTRIES}

# Index by ISO code so stored ``orders.country_code`` values resolve back to
# their display metadata (names, dial code, flag).
_BY_CODE: dict[str, Country] = {c.code: c for c in _COUNTRIES}

# Longest calling code we support (probe from this length down to 1).
_MAX_DIAL_LEN = max(len(c.dial_code) for c in _COUNTRIES)


def country_by_code(code: str | None) -> Country:
    """Resolve a stored ISO alpha-2 code back to its :class:`Country` metadata.

    Returns :data:`UNKNOWN_COUNTRY` for empty/unrecognised codes (including the
    sentinel ``"XX"`` itself).
    """
    if not code:
        return UNKNOWN_COUNTRY
    return _BY_CODE.get(code.upper(), UNKNOWN_COUNTRY)


def country_from_phone(phone: str | None) -> Country:
    """Map a normalized/international phone number to its country.

    Uses longest-prefix matching against the calling-code table. Returns
    :data:`UNKNOWN_COUNTRY` when *phone* is empty, non-numeric, or its leading
    digits do not match any known calling code (e.g. a bare local number that
    was not defaulted to Saudi).
    """
    if not phone:
        return UNKNOWN_COUNTRY
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    if not digits:
        return UNKNOWN_COUNTRY
    for length in range(min(_MAX_DIAL_LEN, len(digits)), 0, -1):
        match = _BY_DIAL.get(digits[:length])
        if match is not None:
            return match
    return UNKNOWN_COUNTRY
