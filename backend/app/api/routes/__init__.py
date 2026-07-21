"""Aggregate router mounting every API route module."""

from fastapi import APIRouter

from app.api.routes import (
    auth,
    customers,
    dashboard,
    data_quality,
    exports,
    imports,
    orders,
    payments,
    products,
    settings as settings_routes,
    suggestions,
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
api_router.include_router(suggestions.router, prefix="/suggestions", tags=["suggestions"])
