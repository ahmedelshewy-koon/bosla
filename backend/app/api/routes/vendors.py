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


@router.get("")
def list_vendors(limit: int | None = Query(None), f: AnalyticsFilter = Depends(analytics_filter_params),
                 db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(az.vendors(db, f, limit))


@router.get("/{name}")
def vendor_detail(name: str, f: AnalyticsFilter = Depends(analytics_filter_params),
                  db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    scoped = f.model_copy()
    scoped.vendor_name = name
    vendors = az.vendors(db, scoped)
    kpi = next((v for v in vendors if v["vendor_name"] == name), None)
    return ok({
        "vendor_name": name,
        "kpi": kpi,
        "products": az.products(db, scoped, limit=50),
        "trends": az.trends(db, scoped, "monthly"),
        "payments": az.payments(db, scoped, "payment_method"),
        "statuses": az.statuses(db, scoped),
    })
