"""Aggregate router mounting every API route module."""

from fastapi import APIRouter

from app.api.routes import (
    auth,
    customers,
    dashboard,
    data_quality,
    exports,
    imports,
    integrations,
    jobs,
    memberships,
    organizations,
    orders,
    payments,
    products,
    settings as settings_routes,
    shifts,
    site_analytics,
    suggestions,
    stores,
    users,
    vendors,
)

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(imports.router, prefix="/imports", tags=["imports"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(orders.router, prefix="/orders", tags=["orders"])
api_router.include_router(customers.router, prefix="/customers", tags=["customers"])
api_router.include_router(vendors.router, prefix="/vendors", tags=["vendors"])
api_router.include_router(products.router, prefix="/products", tags=["products"])
api_router.include_router(payments.router, prefix="/payments", tags=["payments"])
api_router.include_router(data_quality.router, prefix="/data-quality", tags=["data-quality"])
api_router.include_router(exports.router, prefix="/exports", tags=["exports"])
api_router.include_router(settings_routes.router, prefix="/settings", tags=["settings"])
api_router.include_router(shifts.router, prefix="/shifts", tags=["shifts"])
api_router.include_router(suggestions.router, prefix="/suggestions", tags=["suggestions"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"])
api_router.include_router(integrations.router, prefix="/integrations", tags=["integrations"])
api_router.include_router(site_analytics.router, prefix="/site-analytics", tags=["site-analytics"])
api_router.include_router(organizations.router, prefix="/organizations", tags=["organizations"])
api_router.include_router(
    stores.router,
    prefix="/organizations/{organization_id}/stores",
    tags=["stores"],
)
api_router.include_router(
    memberships.router,
    prefix="/organizations/{organization_id}/memberships",
    tags=["memberships"],
)
