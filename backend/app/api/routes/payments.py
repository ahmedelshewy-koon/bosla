from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ok
from app.schemas.filters import AnalyticsFilter, analytics_filter_params
from app.services import analytics_service as az

router = APIRouter()


@router.get("/summary")
def summary(f: AnalyticsFilter = Depends(analytics_filter_params),
            db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok({
        "methods": az.payments(db, f, "payment_method"),
        "types": az.payments(db, f, "payment_type"),
        "brands": az.payments(db, f, "payment_brand"),
    })


@router.get("/methods")
def methods(f: AnalyticsFilter = Depends(analytics_filter_params),
            db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(az.payments(db, f, "payment_method"))


@router.get("/types")
def types(f: AnalyticsFilter = Depends(analytics_filter_params),
          db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(az.payments(db, f, "payment_type"))


@router.get("/brands")
def brands(f: AnalyticsFilter = Depends(analytics_filter_params),
           db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(az.payments(db, f, "payment_brand"))
