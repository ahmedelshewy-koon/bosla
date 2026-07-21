"""Deterministic, explainable insights (section 29).

No generative statements — every insight is derived from a query and carries the
numbers that justify it, so it is fully reproducible.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.schemas.filters import AnalyticsFilter
from app.services import analytics_service as az
from app.services import incomplete_service


def build_insights(db: Session, f: AnalyticsFilter) -> list[dict]:
    insights: list[dict] = []

    vendors = az.vendors(db, f, limit=1)
    if vendors:
        top = vendors[0]
        insights.append({
            "type": "top_vendor",
            "message_ar": f"المورد {top['vendor_name']} حقق أعلى مبيعات خلال الفترة المحددة ({top['total_sales']:,.0f})",
            "message_en": f"Vendor {top['vendor_name']} had the highest sales in the selected period",
            "value": top["total_sales"],
        })

    products = az.products(db, f, limit=100)
    if products:
        # Product with the highest incomplete rate is derived separately below;
        # here surface the single most profitable product deterministically.
        best = max(products, key=lambda p: p["total_profit"])
        insights.append({
            "type": "most_profitable_product",
            "message_ar": f"المنتج {best['product_name']} هو الأعلى ربحية ({best['total_profit']:,.0f})",
            "message_en": f"Product {best['product_name']} is the most profitable",
            "value": best["total_profit"],
        })

    inc = incomplete_service.summary(db, f)
    if inc["incomplete_count"]:
        insights.append({
            "type": "incomplete_orders",
            "message_ar": f"يوجد {inc['incomplete_count']} طلب غير مكتمل بقيمة {inc['incomplete_value']:,.0f}",
            "message_en": f"There are {inc['incomplete_count']} incomplete orders",
            "value": inc["incomplete_count"],
        })
        if inc["older_than_48h"]:
            insights.append({
                "type": "aging_orders",
                "message_ar": f"{inc['older_than_48h']} طلب غير مكتمل مضى عليه أكثر من 48 ساعة",
                "message_en": f"{inc['older_than_48h']} incomplete orders are older than 48 hours",
                "value": inc["older_than_48h"],
            })

    payments = az.payments(db, f, "payment_brand")
    missing_payment = next((p for p in payments if p["value"] == "غير متوفر"), None)
    if missing_payment and missing_payment["orders"]:
        insights.append({
            "type": "missing_payment_brand",
            "message_ar": f"عدد الطلبات الناقصة في payment_brand هو {missing_payment['orders']} طلبًا",
            "message_en": f"{missing_payment['orders']} orders are missing payment_brand",
            "value": missing_payment["orders"],
        })

    return insights


def alerts(db: Session, f: AnalyticsFilter) -> dict:
    """Incomplete-order alerts + data-quality warnings + insights for the dashboard."""
    from app.services import data_quality_summary as dqs

    inc = incomplete_service.summary(db, f)
    dq = dqs.summary(db, f)
    return {
        "incomplete": inc,
        "data_quality": {
            "critical": dq["critical"],
            "high": dq["high"],
            "total_issues": dq["total_issues"],
            "duplicate_order_count": dq["duplicate_order_count"],
            "invalid_date_count": dq["invalid_date_count"],
            "unknown_status_count": dq["unknown_status_count"],
        },
        "insights": build_insights(db, f),
    }
