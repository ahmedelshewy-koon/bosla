from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ok
from app.schemas.filters import AnalyticsFilter, analytics_filter_params
from app.core.rate_limit import user_rate_limit
from app.schemas.lifecycle import LifecycleFilter, lifecycle_filter_params
from app.services import customer_analytics, lifecycle_service

router = APIRouter()


# NOTE: static /lifecycle/* routes must be declared before the /{key} routes
# below, otherwise "lifecycle" would be captured as a customer key.
@router.get("/lifecycle/summary")
def lifecycle_summary(
    f: LifecycleFilter = Depends(lifecycle_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(lifecycle_service.summary(db, f))


@router.get("/lifecycle/trends")
def lifecycle_trends(
    group_by: str = Query("month", pattern="^(month|week)$"),
    f: LifecycleFilter = Depends(lifecycle_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(lifecycle_service.trends(db, f, group_by))


@router.get("/lifecycle/movements", dependencies=[
    Depends(user_rate_limit("lifecycle_movements", "RATE_LIMIT_HEAVY_QUERY_PER_MINUTE")),
])
def lifecycle_movements(
    segment: str = Query("new"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    q: str | None = Query(None, max_length=128),
    f: LifecycleFilter = Depends(lifecycle_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(lifecycle_service.movements(db, f, segment, page, page_size, q))


@router.get("")
def list_customers(
    segment: str = Query("all"),
    inactivity_days: int | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(
        customer_analytics.CUSTOMERS_PAGE_SIZE_DEFAULT,
        ge=1,
        le=customer_analytics.CUSTOMERS_PAGE_SIZE_MAX,
    ),
    f: AnalyticsFilter = Depends(analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(
        customer_analytics.list_customers_page(
            db, f, segment, inactivity_days, page=page, page_size=page_size
        )
    )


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
    f: LifecycleFilter = Depends(lifecycle_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    detail = customer_analytics.customer_detail(db, f, key)
    detail["lifecycle"] = lifecycle_service.customer_lifecycle(db, f, key)
    return ok(detail)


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
