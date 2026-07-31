"""Aggregate router mounting every API route module."""

from fastapi import APIRouter, Depends

from app.api.deps import get_request_store_context

from app.api.routes import (
    audit_events,
    auth,
    customers,
    dashboard,
    data_quality,
    exports,
    imports,
    integrations,
    invitations,
    jobs,
    memberships,
    organizations,
    organization_users,
    orders,
    payments,
    products,
    security_alerts,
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
api_router.include_router(invitations.router, prefix="/auth/invitations", tags=["invitations"])
api_router.include_router(audit_events.router, prefix="/audit-events", tags=["audit"])
api_router.include_router(security_alerts.router, prefix="/security-alerts", tags=["security-alerts"])

_store_context = [Depends(get_request_store_context)]
api_router.include_router(imports.router, prefix="/imports", tags=["imports"], dependencies=_store_context)
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"], dependencies=_store_context)
api_router.include_router(orders.router, prefix="/orders", tags=["orders"], dependencies=_store_context)
api_router.include_router(customers.router, prefix="/customers", tags=["customers"], dependencies=_store_context)
api_router.include_router(vendors.router, prefix="/vendors", tags=["vendors"], dependencies=_store_context)
api_router.include_router(products.router, prefix="/products", tags=["products"], dependencies=_store_context)
api_router.include_router(payments.router, prefix="/payments", tags=["payments"], dependencies=_store_context)
api_router.include_router(data_quality.router, prefix="/data-quality", tags=["data-quality"], dependencies=_store_context)
api_router.include_router(exports.router, prefix="/exports", tags=["exports"], dependencies=_store_context)
api_router.include_router(settings_routes.router, prefix="/settings", tags=["settings"], dependencies=_store_context)
api_router.include_router(shifts.router, prefix="/shifts", tags=["shifts"], dependencies=_store_context)
api_router.include_router(suggestions.router, prefix="/suggestions", tags=["suggestions"], dependencies=_store_context)
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(jobs.router, prefix="/jobs", tags=["jobs"], dependencies=_store_context)
api_router.include_router(integrations.router, prefix="/integrations", tags=["integrations"])
api_router.include_router(site_analytics.router, prefix="/site-analytics", tags=["site-analytics"], dependencies=_store_context)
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
api_router.include_router(
    organization_users.router,
    prefix="/organizations/{organization_id}/users",
    tags=["organization-users"],
)
