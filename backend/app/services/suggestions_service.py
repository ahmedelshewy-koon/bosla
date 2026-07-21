"""Deterministic "which products to promote" suggestions (section 32).

Every suggestion is a rule evaluated against ``analytics_service.products()``
aggregates — current period, optionally compared with the immediately
preceding period of equal length. No generative/ML component: each reason
carries the numbers that justify it, so it is fully reproducible, matching
``insights_service``'s explainability philosophy.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.product_suggestion import ProductSuggestionAction
from app.schemas.filters import AnalyticsFilter
from app.services import analytics_service as az

DECLINE_THRESHOLD_PCT = -15.0
TOP_SELLER_COUNT = 5
# Not a target count: only products that clear both the reason bar and the
# margin-floor pricing bar are ever returned. This is a generous safety
# ceiling in case an unusual filter combination qualifies many at once.
DEFAULT_LIMIT = 50

# Offer-price math: discount only as deep as the profit margin can absorb,
# never below MIN_MARGIN_FLOOR_PCT, and capped so the offer stays a sane,
# recognisable "sale" rather than an arbitrary markdown.
MIN_MARGIN_FLOOR_PCT = 15.0
MAX_DISCOUNT_PCT = 25.0
DISCOUNT_CUSHION_FRACTION = 0.5
MIN_MEANINGFUL_DISCOUNT_PCT = 5.0


def _median(values: list[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    mid = n // 2
    return float(s[mid]) if n % 2 else (s[mid - 1] + s[mid]) / 2


def _suggest_price(p: dict) -> dict | None:
    """A discount deep enough to matter, shallow enough to keep margin >= the
    floor. Returns ``None`` when there's no meaningful room to discount
    (thin/negative margin) — such a product shouldn't be recommended for a
    price-based offer at all."""
    quantity = p["quantity"]
    average_price = p["average_price"]
    if quantity <= 0 or average_price <= 0:
        return None

    unit_cost = p["total_cost"] / quantity
    floor_price = unit_cost / (1 - MIN_MARGIN_FLOOR_PCT / 100)
    max_discount_pct = max(0.0, (average_price - floor_price) / average_price * 100)
    discount_pct = min(max_discount_pct * DISCOUNT_CUSHION_FRACTION, MAX_DISCOUNT_PCT)
    if discount_pct < MIN_MEANINGFUL_DISCOUNT_PCT:
        return None

    suggested_price = round(average_price * (1 - discount_pct / 100), 2)
    margin_after = round((suggested_price - unit_cost) / suggested_price * 100, 2) if suggested_price > 0 else 0.0
    return {
        "current_price": round(average_price, 2),
        "suggested_price": suggested_price,
        "discount_pct": round(discount_pct, 1),
        "margin_after_discount": margin_after,
    }


def suggestions(
    db: Session, f: AnalyticsFilter, include_handled: bool = False, limit: int = DEFAULT_LIMIT
) -> list[dict]:
    current = az.products(db, f)
    if not current:
        return []

    previous_sales_by_name: dict[str, float] = {}
    prev_f = az.previous_period_filter(f)
    if prev_f:
        previous_sales_by_name = {p["product_name"]: p["total_sales"] for p in az.products(db, prev_f)}

    active = [p for p in current if p["total_sales"] > 0]
    median_margin = _median([p["profit_margin"] for p in active])
    median_orders = _median([p["distinct_orders"] for p in active])

    top_sellers = {
        p["product_name"]
        for p in sorted(current, key=lambda p: p["total_sales"], reverse=True)[:TOP_SELLER_COUNT]
        if p["total_sales"] > 0
    }

    actions = {
        row.product_name: row.status
        for row in db.execute(select(ProductSuggestionAction)).scalars().all()
    }

    results: list[dict] = []
    for p in current:
        name = p["product_name"]
        status = actions.get(name, "pending")
        if not include_handled and status != "pending":
            continue

        reasons: list[dict] = []
        score = 0.0
        growth_pct = None

        if name in previous_sales_by_name:
            g = az.growth(p["total_sales"], previous_sales_by_name[name])
            growth_pct = g["growth_pct"]
            if growth_pct is not None and growth_pct <= DECLINE_THRESHOLD_PCT:
                reasons.append({
                    "type": "declining_sales",
                    "message_ar": f"مبيعات المنتج انخفضت بنسبة {abs(growth_pct):.0f}% مقارنة بالفترة السابقة",
                    "message_en": f"Sales dropped {abs(growth_pct):.0f}% vs. the previous period",
                    "metric": growth_pct,
                })
                score += 100 + min(abs(growth_pct), 100)

        if p["total_sales"] > 0 and p["profit_margin"] > median_margin and p["distinct_orders"] < median_orders:
            reasons.append({
                "type": "high_margin_low_volume",
                "message_ar": f"هامش ربح مرتفع ({p['profit_margin']:.0f}%) لكن مبيعات منخفضة — فرصة نمو غير مستغلة",
                "message_en": f"High margin ({p['profit_margin']:.0f}%) but low sales volume — untapped opportunity",
                "metric": p["profit_margin"],
            })
            score += 50 + p["profit_margin"]

        if name in top_sellers:
            reasons.append({
                "type": "top_seller_momentum",
                "message_ar": "من أفضل المنتجات مبيعًا حاليًا — عزّز الزخم بعرض",
                "message_en": "Currently a top performer — reinforce the momentum with an offer",
                "metric": p["total_sales"],
            })
            score += 30

        if not reasons:
            continue

        offer = _suggest_price(p)
        if not offer:
            continue

        results.append({
            **p,
            "growth_pct": growth_pct,
            "reasons": reasons,
            "status": status,
            "score": round(score, 2),
            "offer": offer,
        })

    results.sort(key=lambda r: r["score"], reverse=True)
    return results[:limit]


def set_action(db: Session, product_name: str, status: str, note: str | None, user_id: int) -> dict:
    existing = db.execute(
        select(ProductSuggestionAction).where(ProductSuggestionAction.product_name == product_name)
    ).scalar_one_or_none()

    if status == "pending":
        if existing:
            db.delete(existing)
            db.commit()
        return {"product_name": product_name, "status": "pending", "note": None}

    if existing:
        existing.status = status
        existing.note = note
        existing.acted_by = user_id
    else:
        db.add(ProductSuggestionAction(product_name=product_name, status=status, note=note, acted_by=user_id))
    db.commit()
    return {"product_name": product_name, "status": status, "note": note}
