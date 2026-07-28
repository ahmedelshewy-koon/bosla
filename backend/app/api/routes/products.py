from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ok
from app.schemas.filters import AnalyticsFilter, analytics_filter_params
from app.services import analytics_service as az

router = APIRouter()


@router.get("/brands")
def brand_options(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(az.brand_options(db))


@router.get("")
def list_products(limit: int | None = Query(None), order_by: str = Query("sales"),
                  f: AnalyticsFilter = Depends(analytics_filter_params),
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(az.products(db, f, limit, order_by))


@router.get("/{name}")
def product_detail(name: str, f: AnalyticsFilter = Depends(analytics_filter_params),
                   db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    scoped = f.model_copy()
    scoped.product_name = name
    products = az.products(db, scoped)
    kpi = next((p for p in products if p["product_name"] == name), None)
    return ok({
        "product_name": name,
        "kpi": kpi,
        "trends": az.trends(db, scoped, "monthly"),
        "payments": az.payments(db, scoped, "payment_method"),
        "statuses": az.statuses(db, scoped),
    })
