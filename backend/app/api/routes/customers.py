from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ok
from app.schemas.filters import AnalyticsFilter, analytics_filter_params
from app.services import customer_analytics

router = APIRouter()


@router.get("")
def list_customers(
    segment: str = Query("all"),
    inactivity_days: int | None = Query(None),
    f: AnalyticsFilter = Depends(analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(customer_analytics.list_customers(db, f, segment, inactivity_days))


@router.get("/rankings")
def rankings(
    tab: str = Query("top_spending"),
    limit: int = Query(20, ge=1, le=100),
    f: AnalyticsFilter = Depends(analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(customer_analytics.rankings(db, f, tab, limit))


@router.get("/{key}")
def customer_detail(
    key: str,
    f: AnalyticsFilter = Depends(analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(customer_analytics.customer_detail(db, f, key))


@router.get("/{key}/analytics")
def customer_analytics_view(
    key: str,
    f: AnalyticsFilter = Depends(analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(customer_analytics.customer_detail(db, f, key))


@router.get("/{key}/orders")
def customer_orders(
    key: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    f: AnalyticsFilter = Depends(analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    from app.services import orders_service

    scoped = f.model_copy()
    scoped.customer_key = key
    return ok(orders_service.list_orders(db, scoped, page=page, page_size=page_size))
