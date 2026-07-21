from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ok
from app.schemas.filters import AnalyticsFilter, analytics_filter_params
from app.services import incomplete_service, orders_service

router = APIRouter()


@router.get("")
def list_orders(
    search: str | None = Query(None),
    sort_by: str = Query("created_at"),
    sort_dir: str = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    f: AnalyticsFilter = Depends(analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(orders_service.list_orders(db, f, search, sort_by, sort_dir, page, page_size))


@router.get("/incomplete")
def incomplete(
    include_cancelled: bool = Query(False),
    include_refunded: bool = Query(False),
    search: str | None = Query(None),
    min_age_hours: int | None = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    f: AnalyticsFilter = Depends(analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok({
        "summary": incomplete_service.summary(db, f, include_cancelled, include_refunded),
        "list": incomplete_service.listing(
            db, f, include_cancelled, include_refunded, search, min_age_hours, page, page_size
        ),
    })


@router.get("/{order_id}")
def order_detail(order_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(orders_service.order_detail(db, order_id))
