"""Deterministic "which products to promote" suggestions (section 32).

Every suggestion is a rule evaluated against ``analytics_service.products()``
aggregates — current period, optionally compared with the immediately
preceding period of equal length. No generative/ML component: each reason
carries the numbers that justify it, so it is fully reproducible.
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

# A product with only 1-2 sales has no reliable average price/margin — one
# odd-priced sale can look like a huge "opportunity" that isn't real. Also
# guards the price-suggestion math below, which needs a trustworthy average.
MIN_SAMPLE_ORDERS = 3

# Offer-price math: give away at most DISCOUNT_CUSHION_FRACTION of the
# product's own current profit-per-unit, so the discount always scales to
# what that specific product can actually afford — a flat percentage floor
# (e.g. "always keep 15% margin") doesn't work here: this catalog's real
# margins run ~2-15% (median ~8%), so a fixed 15% floor would reject nearly
# every product regardless of how much real profit it carries.
MAX_DISCOUNT_PCT = 25.0
DISCOUNT_CUSHION_FRACTION = 0.5
MIN_MEANINGFUL_DISCOUNT_PCT = 2.0


def _median(values: list[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    mid = n // 2
    return float(s[mid]) if n % 2 else (s[mid - 1] + s[mid]) / 2


def _suggest_price(p: dict) -> dict | None:
    """A discount worth up to half of the product's own real profit-per-unit,
    so it always keeps the other half — scales to each product individually
    instead of assuming a flat percentage margin every product must clear.
    Returns ``None`` when there's no real profit to discount from, or when
    the affordable discount is too small to read as an actual offer."""
    quantity = p["quantity"]
    average_price = p["average_price"]
    if quantity <= 0 or average_price <= 0:
        return None
    if p["distinct_orders"] < MIN_SAMPLE_ORDERS:
        return None
    if p["total_cost"] <= 0:
        # sum(cost_sold) resolving to 0 across every line almost always means
        # the cost column was blank/zero in the source file, not a genuinely
        # free product. Trusting it computes an impossible ~100% margin and
        # an offer price with no real cost behind it.
        return None

    unit_cost = p["total_cost"] / quantity
    unit_profit = average_price - unit_cost
    if unit_profit <= 0:
        return None

    discount_value = unit_profit * DISCOUNT_CUSHION_FRACTION
    discount_pct = min(discount_value / average_price * 100, MAX_DISCOUNT_PCT)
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
    median_orders = _median([p["distinct_orders"] for p in active])
    # Profit margin (%) is nearly useless for ranking a catalog of items that
    # share one markup ratio (e.g. every "coins" package at ~10% margin) —
    # nothing would ever stand out. Real SAR profit per order is what
    # actually differs: a 2,000,000-coins package selling half as often as
    # the 1,000,000 one but earning 2x the profit per sale is the real
    # opportunity, even though both sit at ~10% margin.
    median_profit_per_order = _median([
        p["total_profit"] / p["distinct_orders"] for p in active if p["distinct_orders"] > 0
    ])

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

        profit_per_order = p["total_profit"] / p["distinct_orders"] if p["distinct_orders"] else 0.0
        if (
            p["total_sales"] > 0
            and p["distinct_orders"] >= MIN_SAMPLE_ORDERS
            and p["total_cost"] > 0
            and profit_per_order > median_profit_per_order
            and p["distinct_orders"] < median_orders
        ):
            reasons.append({
                "type": "high_margin_low_volume",
                "message_ar": (
                    f"ربح حقيقي {profit_per_order:,.0f} ريال لكل طلب "
                    f"(أعلى من متوسط المنتجات {median_profit_per_order:,.0f} ريال) "
                    f"لكن عدد الطلبات منخفض ({p['distinct_orders']} طلب) — فرصة نمو غير مستغلة"
                ),
                "message_en": (
                    f"Real profit of {profit_per_order:,.0f} SAR per order "
                    f"(above the {median_profit_per_order:,.0f} SAR median) "
                    f"but low order volume ({p['distinct_orders']} orders) — untapped opportunity"
                ),
                "metric": round(profit_per_order, 2),
            })
            score += 50 + min(profit_per_order, 200)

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
