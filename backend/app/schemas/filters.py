"""The single shared analytics filter model (section 34).

Every dashboard endpoint accepts the same filters via ``AnalyticsFilter`` so the
whole dashboard stays consistent. Parsed from typed query params in the routes.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import Query
from pydantic import BaseModel

from app.core.constants import SalesStatusScope


class AnalyticsFilter(BaseModel):
    date_from: datetime | None = None
    date_to: datetime | None = None
    customer_key: str | None = None
    vendor_name: str | None = None
    brand_name: str | None = None
    product_name: str | None = None
    product_id: str | None = None
    order_status: str | None = None
    payment_method: str | None = None
    payment_type: str | None = None
    payment_brand: str | None = None
    country_code: str | None = None
    import_id: int | None = None
    sales_status_scope: SalesStatusScope = SalesStatusScope.COMPLETED_ONLY

    def cache_key(self) -> str:
        return "|".join(
            f"{k}={v}" for k, v in sorted(self.model_dump(exclude_none=True).items())
        )


def analytics_filter_params(
    date_from: datetime | None = Query(None, description="بداية الفترة"),
    date_to: datetime | None = Query(None, description="نهاية الفترة"),
    customer_key: str | None = Query(None),
    vendor_name: str | None = Query(None),
    brand_name: str | None = Query(None),
    product_name: str | None = Query(None),
    product_id: str | None = Query(None),
    order_status: str | None = Query(None),
    payment_method: str | None = Query(None),
    payment_type: str | None = Query(None),
    payment_brand: str | None = Query(None),
    country_code: str | None = Query(None, description="كود الدولة (ISO alpha-2)"),
    import_id: int | None = Query(None),
    sales_status_scope: SalesStatusScope = Query(SalesStatusScope.COMPLETED_ONLY),
) -> AnalyticsFilter:
    """FastAPI dependency turning typed query params into an ``AnalyticsFilter``."""
    return AnalyticsFilter(
        date_from=date_from, date_to=date_to, customer_key=customer_key,
        vendor_name=vendor_name, brand_name=brand_name, product_name=product_name, product_id=product_id,
        order_status=order_status, payment_method=payment_method,
        payment_type=payment_type, payment_brand=payment_brand,
        country_code=country_code,
        import_id=import_id, sales_status_scope=sales_status_scope,
    )
