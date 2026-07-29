"""Site Analytics: GA4 reports for the Ish7an property + reconciliation
against Bosla's own orders. Read-only for every authenticated role (same RBAC
level as the rest of the analytics surface) — there is nothing to mutate here.

Every handler resolves the connected GA4 property first via
``ga4_service.require_connected_property``, which raises a clear bilingual
error (``GA4_NOT_CONNECTED`` / ``GA4_PROPERTY_NOT_SELECTED``) before any
report is attempted.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.rate_limit import user_rate_limit
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ok
from app.schemas.ga4 import SiteAnalyticsFilter, site_analytics_filter_params
from app.services import site_analytics_service

router = APIRouter()

_read_rate_limit = Depends(user_rate_limit("site_analytics", "RATE_LIMIT_SITE_ANALYTICS_PER_MINUTE"))


@router.get("/overview", dependencies=[_read_rate_limit])
def overview(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(site_analytics_service.overview(db, f).model_dump(mode="json"))


@router.get("/realtime", dependencies=[_read_rate_limit])
def realtime(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return ok(site_analytics_service.realtime(db).model_dump(mode="json"))


@router.get("/acquisition", dependencies=[_read_rate_limit])
def acquisition(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok([r.model_dump(mode="json") for r in site_analytics_service.acquisition(db, f)])


@router.get("/campaigns", dependencies=[_read_rate_limit])
def campaigns(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok([r.model_dump(mode="json") for r in site_analytics_service.campaigns(db, f)])


@router.get("/geo", dependencies=[_read_rate_limit])
def geo(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok([r.model_dump(mode="json") for r in site_analytics_service.geo(db, f)])


@router.get("/devices", dependencies=[_read_rate_limit])
def devices(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok([r.model_dump(mode="json") for r in site_analytics_service.devices(db, f)])


@router.get("/pages", dependencies=[_read_rate_limit])
def pages(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok([r.model_dump(mode="json") for r in site_analytics_service.top_pages(db, f)])


@router.get("/daily-trend", dependencies=[_read_rate_limit])
def daily_trend(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(
        [r.model_dump(mode="json") for r in site_analytics_service.daily_trend(db, f)]
    )


@router.get("/landing-pages", dependencies=[_read_rate_limit])
def landing_pages(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(
        [r.model_dump(mode="json") for r in site_analytics_service.landing_pages(db, f)]
    )


@router.get("/transactions", dependencies=[_read_rate_limit])
def transactions(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(
        [r.model_dump(mode="json") for r in site_analytics_service.transactions(db, f)]
    )


@router.get("/products", dependencies=[_read_rate_limit])
def products(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok([r.model_dump(mode="json") for r in site_analytics_service.top_products(db, f)])


@router.get("/ecommerce-funnel", dependencies=[_read_rate_limit])
def ecommerce_funnel(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok([s.model_dump(mode="json") for s in site_analytics_service.ecommerce_funnel(db, f)])


@router.get("/purchases", dependencies=[_read_rate_limit])
def purchases(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(site_analytics_service.purchases_revenue(db, f).model_dump(mode="json"))


@router.get("/reconciliation", dependencies=[_read_rate_limit])
def reconciliation(
    f: SiteAnalyticsFilter = Depends(site_analytics_filter_params),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    return ok(site_analytics_service.reconciliation(db, f).model_dump(mode="json"))
