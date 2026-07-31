"""Payment-method classification helpers.

Loyalty-points redemptions ("POINT", "Points", "نقاط ولاء", …) are not real cash
payments — the customer redeems reward points instead of paying money. Such orders
therefore have no monetary total and no card type/brand by design, so those absences
must not be treated as data-quality problems (section 14/17).
"""

from __future__ import annotations

import re

from sqlalchemy import ColumnElement, and_, case, func, literal, not_, or_

from app.utils.text import strip_invisible

# English loyalty/redemption tokens matched as whole words (so "point of sale" /
# a POS payment is never mistaken for a points payment).
_LOYALTY_WORDS: set[str] = {
    "point", "points", "pts", "loyalty", "reward", "rewards",
    "redeem", "redemption", "redeemed",
}

# Arabic loyalty tokens matched as substrings (Arabic has no word case/spacing
# guarantees; these are specific enough not to collide with cash methods).
_LOYALTY_AR: tuple[str, ...] = (
    "نقاط", "نقطة", "نقاطي", "ولاء", "مكاف", "استبدال",
)

PAYMENT_BRAND_APPLE_PAY = "Apple Pay"
PAYMENT_BRAND_VISA = "Visa"
PAYMENT_BRAND_MASTERCARD = "Mastercard"
PAYMENT_BRAND_VISA_MASTERCARD = "Visa / Mastercard"
PAYMENT_BRAND_MADA = "Mada"
PAYMENT_BRAND_STC_PAY = "STC Pay"
PAYMENT_BRAND_URPAY = "urpay"
PAYMENT_BRAND_CREDIT_CARD = "Credit Card"
PAYMENT_BRAND_POINTS = "POINT"


def _compact_payment_brand(value: str) -> str:
    return re.sub(r"[\s_\-/]+", "", strip_invisible(value).strip().lower())


def normalize_payment_brand(brand: object | None) -> str | None:
    """Collapse spelling/case/separator variants into one display brand."""
    if brand is None:
        return None
    original = strip_invisible(str(brand)).strip()
    if not original:
        return None

    compact = _compact_payment_brand(original)
    if "applepay" in compact or "ابلباي" in compact or "أبلباي" in compact:
        return PAYMENT_BRAND_APPLE_PAY
    if "visa" in compact and "master" in compact:
        return PAYMENT_BRAND_VISA_MASTERCARD
    if compact in {"master", "mastercard"}:
        return PAYMENT_BRAND_MASTERCARD
    if compact == "visa":
        return PAYMENT_BRAND_VISA
    if compact == "mada":
        return PAYMENT_BRAND_MADA
    if compact == "stcpay":
        return PAYMENT_BRAND_STC_PAY
    if compact == "urpay":
        return PAYMENT_BRAND_URPAY
    if compact in {"creditcard", "card"}:
        return PAYMENT_BRAND_CREDIT_CARD
    if compact in {"point", "points", "loyaltypoints"}:
        return PAYMENT_BRAND_POINTS
    return original


def normalized_payment_brand_sql(brand_col):
    """SQL mirror of :func:`normalize_payment_brand` for legacy stored values."""
    original = func.trim(brand_col)
    compact = func.lower(original)
    for separator in (" ", "_", "-", "/"):
        compact = func.replace(compact, separator, "")

    apple_pay = or_(
        compact.like("%applepay%"),
        compact.like("%ابلباي%"),
        compact.like("%أبلباي%"),
    )
    visa_mastercard = and_(compact.like("%visa%"), compact.like("%master%"))

    return case(
        (or_(brand_col.is_(None), original == ""), literal(None)),
        (apple_pay, literal(PAYMENT_BRAND_APPLE_PAY)),
        (visa_mastercard, literal(PAYMENT_BRAND_VISA_MASTERCARD)),
        (compact.in_(("master", "mastercard")), literal(PAYMENT_BRAND_MASTERCARD)),
        (compact == "visa", literal(PAYMENT_BRAND_VISA)),
        (compact == "mada", literal(PAYMENT_BRAND_MADA)),
        (compact == "stcpay", literal(PAYMENT_BRAND_STC_PAY)),
        (compact == "urpay", literal(PAYMENT_BRAND_URPAY)),
        (compact.in_(("creditcard", "card")), literal(PAYMENT_BRAND_CREDIT_CARD)),
        (compact.in_(("point", "points", "loyaltypoints")), literal(PAYMENT_BRAND_POINTS)),
        else_=original,
    )


def is_loyalty_points_payment(method: object | None) -> bool:
    """True when a payment method denotes a loyalty-points / rewards redemption."""
    if method is None:
        return False
    text = strip_invisible(str(method)).strip().lower()
    if not text:
        return False
    # "point of sale" / POS is a cash channel, not a points redemption.
    if "sale" in text:
        return False
    words = set(re.findall(r"[a-z]+", text))
    if words & _LOYALTY_WORDS:
        return True
    return any(tok in text for tok in _LOYALTY_AR)


def loyalty_points_sql(method_col) -> ColumnElement[bool]:
    """SQL mirror of :func:`is_loyalty_points_payment`, for use inside aggregations.

    Per-row Python evaluation isn't available in a ``GROUP BY``, so this builds an
    equivalent SQLAlchemy predicate: a case-insensitive match on the same loyalty
    tokens, still excluding any method containing "sale" (point-of-sale is a cash
    channel, not a points redemption).
    """
    m = func.lower(func.coalesce(method_col, ""))
    matches = or_(*(m.like(f"%{tok}%") for tok in (*_LOYALTY_WORDS, *_LOYALTY_AR)))
    return and_(matches, not_(m.like("%sale%")))
