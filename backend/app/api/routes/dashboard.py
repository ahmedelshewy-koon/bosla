from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ok
from app.schemas.filters import AnalyticsFilter, analytics_filter_params
from app.services import analytics_service as az
from app.services import customer_analytics, insights_service

router = APIRouter()


@router.get("/summary")
def summary(f: AnalyticsFilter = Depends(analytics_filter_params),
            db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    current = az.summary(db, f)
    prev_filter = az.previous_period_filter(f)
    comparison = None
    if prev_filter:
        previous = az.summary(db, prev_filter)
        comparison = {
            "total_sales": az.growth(current["total_sales"], previous["total_sales"]),
            "distinct_orders": az.growth(current["distinct_orders"], previous["distinct_orders"]),
            "total_profit": az.growth(current["total_profit"], previous["total_profit"]),
            "distinct_customers": az.growth(current["distinct_customers"], previous["distinct_customers"]),
        }
    return ok({"kpis": current, "comparison": comparison})


@router.get("/trends")
def trends(group_by: str = Query("daily"), f: AnalyticsFilter = Depends(analytics_filter_params),
           db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok({"group_by": group_by, "series": az.trends(db, f, group_by)})


@router.get("/vendors")
def vendors(limit: int | None = Query(None), f: AnalyticsFilter = Depends(analytics_filter_params),
            db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(az.vendors(db, f, limit))


@router.get("/products")
def products(limit: int | None = Query(None), order_by: str = Query("sales"),
             f: AnalyticsFilter = Depends(analytics_filter_params),
             db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(az.products(db, f, limit, order_by))


@router.get("/payments")
def payments(dimension: str = Query("payment_method"),
             f: AnalyticsFilter = Depends(analytics_filter_params),
             db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(az.payments(db, f, dimension))


@router.get("/customers")
def customers(rank_by: str = Query("top_spending"),
              f: AnalyticsFilter = Depends(analytics_filter_params),
              db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(customer_analytics.rankings(db, f, rank_by, limit=10))


@router.get("/statuses")
def statuses(f: AnalyticsFilter = Depends(analytics_filter_params),
             db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(az.statuses(db, f))


@router.get("/countries")
def countries(f: AnalyticsFilter = Depends(analytics_filter_params),
              db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Per-country purchasing statistics inferred from the customer phone number."""
    return ok(az.countries(db, f))


@router.get("/alerts")
def alerts(f: AnalyticsFilter = Depends(analytics_filter_params),
           db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(insights_service.alerts(db, f))
