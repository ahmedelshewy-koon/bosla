"""Payment-method classification helpers.

Loyalty-points redemptions ("POINT", "Points", "نقاط ولاء", …) are not real cash
payments — the customer redeems reward points instead of paying money. Such orders
therefore have no monetary total and no card type/brand by design, so those absences
must not be treated as data-quality problems (section 14/17).
"""

from __future__ import annotations

import re

from sqlalchemy import ColumnElement, and_, func, not_, or_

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
