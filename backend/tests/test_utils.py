"""Tests for the low-level parsing utilities (sections 7, 11, 12)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from app.utils.country import country_from_phone
from app.utils.dates import parse_date
from app.utils.numbers import is_empty_token, parse_number
from app.utils.payment import is_loyalty_points_payment
from app.utils.phone import normalize_phone
from app.utils.text import normalize_column_name


# --- Column normalization (section 7) ---
def test_column_normalization_variants():
    for variant in ["Created At", "created at", "CREATED_AT", "created-at", "  created_at  "]:
        assert normalize_column_name(variant) == "created_at"


def test_column_normalization_collapses_underscores():
    assert normalize_column_name("order___number") == "order_number"


# --- Numeric parsing (section 11) ---
def test_parse_number_handles_commas_and_currency():
    assert parse_number("1,234.50") == Decimal("1234.50")
    assert parse_number("ر.س 2,000") == Decimal("2000")


def test_parse_number_arabic_digits():
    assert parse_number("١٢٣٤") == Decimal("1234")


def test_parse_number_accounting_parentheses():
    assert parse_number("(500)") == Decimal("-500")


def test_parse_number_empty_returns_none_not_zero():
    for token in ["", "N/A", "NA", "-", "--", "null", "none", "undefined"]:
        assert parse_number(token) is None
        assert is_empty_token(token)


def test_parse_number_text_number():
    assert parse_number("  42 ") == Decimal("42")


# --- Date parsing (section 11) ---
def test_parse_date_with_time_preserves_time():
    pd = parse_date("2026-01-05 14:30:00")
    assert pd.value == datetime(2026, 1, 5, 14, 30, 0)
    assert pd.has_valid_time is True


def test_parse_date_without_time_flags_no_time():
    pd = parse_date("2026-01-05")
    assert pd.value == datetime(2026, 1, 5, 0, 0, 0)
    assert pd.has_valid_time is False


def test_parse_date_excel_serial():
    pd = parse_date(45000)  # 2023-03-15
    assert pd.value is not None and pd.value.year == 2023


def test_parse_date_invalid_returns_none():
    pd = parse_date("not-a-date")
    assert pd.value is None
    assert pd.original == "not-a-date"


# --- Phone normalization (section 12) ---
def test_normalize_saudi_local_number():
    np = normalize_phone("0501234567")
    assert np.normalized == "966501234567"
    assert np.display == "+966501234567"


def test_normalize_phone_with_separators():
    np = normalize_phone("+966 50-123 4567")
    assert np.normalized == "966501234567"


# --- Country detection from phone (section 12) ---
def test_country_from_saudi_normalized_number():
    # A Saudi local number becomes 966… and is attributed to Saudi Arabia.
    country = country_from_phone(normalize_phone("0501234567").normalized)
    assert country.code == "SA"
    assert country.name_ar == "السعودية"


def test_country_from_gulf_and_arab_codes():
    assert country_from_phone("971501234567").code == "AE"   # UAE
    assert country_from_phone("96551234567").code == "KW"    # Kuwait
    assert country_from_phone("201001234567").code == "EG"   # Egypt (2-digit code)
    assert country_from_phone("962791234567").code == "JO"   # Jordan


def test_country_prefix_matching_is_longest_first():
    # 966 (Saudi) and 967 (Yemen) share a 96 prefix — must not collide.
    assert country_from_phone("966501234567").code == "SA"
    assert country_from_phone("967711234567").code == "YE"


def test_country_unknown_for_empty_or_unmatched():
    assert country_from_phone(None).code == "XX"
    assert country_from_phone("").code == "XX"
    assert country_from_phone("01001234567").code == "XX"  # bare local, no country code


# --- Loyalty-points payment detection (section 14) ---
def test_loyalty_points_payment_variants():
    for method in ["POINT", "Points", "points", "Loyalty Points", "نقاط", "نقاط ولاء", "استبدال نقاط"]:
        assert is_loyalty_points_payment(method) is True


def test_loyalty_points_excludes_cash_methods():
    for method in ["HyperPay", "Mada", "Visa", "Apple Pay", "POS", "Point of Sale", "", None]:
        assert is_loyalty_points_payment(method) is False
