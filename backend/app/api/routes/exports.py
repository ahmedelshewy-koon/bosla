"""Synchronous export routes.

All report content comes from ``app.services.export_builders`` — the same
builders that background export jobs use, so sync and async outputs always
match. These endpoints remain for small/filtered workloads (documented);
large exports should go through ``POST /api/jobs/exports/{kind}``.
"""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, Response
from sqlalchemy.orm import Session

from app.api.deps import require_store_exporter
from app.core.rate_limit import user_rate_limit
from app.database.session import get_db
from app.models.user import User
from app.schemas.filters import AnalyticsFilter, analytics_filter_params
from app.schemas.lifecycle import LifecycleFilter, lifecycle_filter_params
from app.schemas.shift import ShiftFilter, shift_filter_params
from app.services import export_builders as eb

# Every export builds a full report in memory — rate-limit the whole router.
router = APIRouter(dependencies=[
    Depends(user_rate_limit("export", "RATE_LIMIT_EXPORT_PER_MINUTE")),
])


def _respond(result: tuple[bytes, str, str]) -> Response:
    content, filename, media_type = result
    return Response(
        content=content, media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.post("/dashboard/excel")
def dashboard_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                    db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.dashboard_excel(db, f))


@router.post("/dashboard/pdf")
@router.post("/report/pdf")
def dashboard_pdf(f: AnalyticsFilter = Depends(analytics_filter_params),
                  db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.dashboard_pdf(db, f))


@router.post("/orders/excel")
def orders_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                 db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.orders_excel(db, f))


@router.post("/incomplete-orders/excel")
def incomplete_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                     db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.incomplete_excel(db, f))


@router.post("/customers/excel")
def customers_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                    db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.customers_excel(db, f))


@router.post("/vendors/excel")
def vendors_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                  db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.vendors_excel(db, f))


@router.post("/products/excel")
def products_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                   db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.products_excel(db, f))


@router.post("/data-quality/excel")
def data_quality_excel(f: AnalyticsFilter = Depends(analytics_filter_params),
                       db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.data_quality_excel(db, f))


@router.post("/customer-lifecycle/excel")
def customer_lifecycle_excel(f: LifecycleFilter = Depends(lifecycle_filter_params),
                             db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.customer_lifecycle_excel(db, f))


@router.post("/customer-lifecycle/pdf")
def customer_lifecycle_pdf(f: LifecycleFilter = Depends(lifecycle_filter_params),
                           db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.customer_lifecycle_pdf(db, f))


@router.post("/customers/{key}/excel")
def customer_excel(key: str, f: LifecycleFilter = Depends(lifecycle_filter_params),
                   db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.customer_excel(db, f, key))


@router.post("/customers/{key}/pdf")
def customer_pdf(key: str, f: LifecycleFilter = Depends(lifecycle_filter_params),
                 db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.customer_pdf(db, f, key))


@router.post("/shifts/excel")
def shift_excel(f: ShiftFilter = Depends(shift_filter_params),
                db: Session = Depends(get_db), user: User = Depends(require_store_exporter)):
    return _respond(eb.shift_excel(db, f))
