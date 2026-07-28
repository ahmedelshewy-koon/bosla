from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ok
from app.schemas.shift import ShiftFilter, shift_filter_params
from app.services import shift_service

router = APIRouter()


@router.get("/brands")
def shift_brand_options(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(shift_service.brand_options(db))


@router.get("/employees")
def shift_employee_options(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(shift_service.employee_options(db))


@router.get("")
def shift_breakdown(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    f: ShiftFilter = Depends(shift_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok({
        "brands": shift_service.brand_breakdown(db, f),
        "daily": shift_service.daily_breakdown(db, f),
        "orders": shift_service.listing(db, f, page, page_size),
    })
