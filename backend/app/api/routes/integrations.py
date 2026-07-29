"""Integrations foundation (Phase 1): status listing + GA4 OAuth connect/select
property/test/disconnect.

Read access (list/detail/status) is available to every authenticated role —
analysts and viewers may see connection status, but never secrets (the service
layer only ever returns ``IntegrationRow``/``GA4StatusOut``, safe projections
with no token field). Connect/select-property/test/disconnect are admin-only.
The OAuth callback itself has no bearer-auth dependency — it's a browser
redirect from Google, which cannot attach an Authorization header — and is
instead protected purely by CSRF state validity (see ``ga4_service``).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.api.deps import (
    TenantContext,
    get_current_user,
    get_request_store_context,
    require_store_writer,
)
from app.core.config import settings
from app.core.exceptions import AppError, ForbiddenError
from app.core.rate_limit import ip_rate_limit, user_rate_limit
from app.database.session import get_db
from app.models.user import User
from app.schemas.common import ok
from app.schemas.ga4 import GA4SelectPropertyRequest
from app.schemas.integrations import (
    CustomIntegrationCreate,
    CustomIntegrationTestRequest,
    CustomIntegrationUpdate,
)
from app.services import ga4_service, integrations_service

router = APIRouter()

_admin_rate_limit = Depends(user_rate_limit("admin_actions", "RATE_LIMIT_ADMIN_ACTIONS_PER_MINUTE"))
_oauth_callback_rate_limit = Depends(ip_rate_limit("ga4_oauth_callback", "RATE_LIMIT_LOGIN_PER_MINUTE"))


def require_external_connectors_enabled() -> None:
    if not settings.EXTERNAL_CONNECTORS_ENABLED:
        raise ForbiddenError(
            "الربط الخارجي سيكون متاحًا لاحقًا.",
            "External connections will be available later.",
        )


@router.get("")
def list_integrations(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    context: TenantContext = Depends(get_request_store_context),
):
    return ok([row.model_dump(mode="json") for row in integrations_service.list_integrations(db)])


@router.post("/custom", dependencies=[_admin_rate_limit, Depends(require_external_connectors_enabled)])
def create_custom_integration(
    body: CustomIntegrationCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_store_writer),
):
    return ok(
        integrations_service.create_custom_integration(db, body, admin).model_dump(mode="json")
    )


@router.post("/custom/test", dependencies=[_admin_rate_limit, Depends(require_external_connectors_enabled)])
def test_custom_integration(
    body: CustomIntegrationTestRequest,
    db: Session = Depends(get_db),
    admin: User = Depends(require_store_writer),
):
    return ok(integrations_service.test_custom_configuration(db, body).model_dump(mode="json"))


@router.patch("/custom/{provider}", dependencies=[_admin_rate_limit, Depends(require_external_connectors_enabled)])
def update_custom_integration(
    provider: str,
    body: CustomIntegrationUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_store_writer),
):
    return ok(
        integrations_service.update_custom_integration(db, provider, body).model_dump(mode="json")
    )


@router.delete("/custom/{provider}", dependencies=[_admin_rate_limit, Depends(require_external_connectors_enabled)])
def delete_custom_integration(
    provider: str,
    db: Session = Depends(get_db),
    admin: User = Depends(require_store_writer),
):
    integrations_service.delete_custom_integration(db, provider)
    return ok({"deleted": True})


@router.get("/{provider}")
def get_integration(
    provider: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    context: TenantContext = Depends(get_request_store_context),
):
    return ok(integrations_service.get_integration(db, provider).model_dump(mode="json"))


# --------------------------------------------------------------------------- #
# GA4 OAuth reporting integration
# --------------------------------------------------------------------------- #
@router.get("/ga4/status")
def ga4_status(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
    context: TenantContext = Depends(get_request_store_context),
):
    return ok(ga4_service.get_status(db).model_dump(mode="json"))


@router.post("/ga4/oauth/start", dependencies=[_admin_rate_limit, Depends(require_external_connectors_enabled)])
def ga4_oauth_start(db: Session = Depends(get_db), admin: User = Depends(require_store_writer)):
    return ok({"authorize_url": ga4_service.start_oauth(db, admin)})


@router.get("/ga4/oauth/callback", dependencies=[_oauth_callback_rate_limit, Depends(require_external_connectors_enabled)])
def ga4_oauth_callback(
    code: str | None = Query(None),
    state: str | None = Query(None),
    error: str | None = Query(None),
    db: Session = Depends(get_db),
):
    # This is a top-level browser navigation from Google — it can only ever
    # redirect back to the SPA, never return JSON to a caller. The Integrations
    # page (not Site Analytics) owns the connect/select-property UI.
    target = f"{settings.FRONTEND_URL.rstrip('/')}/settings/integrations"
    if error or not code or not state:
        return RedirectResponse(f"{target}?ga4=error&reason={error or 'missing_params'}")
    try:
        ga4_service.handle_callback(db, code, state)
    except AppError as exc:
        return RedirectResponse(f"{target}?ga4=error&reason={exc.code.lower()}")
    return RedirectResponse(f"{target}?ga4=connected")


@router.get("/ga4/properties", dependencies=[Depends(require_external_connectors_enabled)])
def ga4_properties(db: Session = Depends(get_db), admin: User = Depends(require_store_writer)):
    return ok([p.model_dump(mode="json") for p in ga4_service.list_properties(db)])


@router.put("/ga4/property", dependencies=[_admin_rate_limit, Depends(require_external_connectors_enabled)])
def ga4_select_property(
    body: GA4SelectPropertyRequest, db: Session = Depends(get_db), admin: User = Depends(require_store_writer)
):
    return ok(
        ga4_service.select_property(
            db, body.account_id, body.property_id, admin.id
        ).model_dump(mode="json")
    )


@router.post("/ga4/test", dependencies=[_admin_rate_limit, Depends(require_external_connectors_enabled)])
def ga4_test(db: Session = Depends(get_db), admin: User = Depends(require_store_writer)):
    return ok(ga4_service.test_connection(db, admin.id).model_dump(mode="json"))


@router.post("/ga4/disconnect", dependencies=[_admin_rate_limit, Depends(require_external_connectors_enabled)])
def ga4_disconnect(db: Session = Depends(get_db), admin: User = Depends(require_store_writer)):
    return ok(ga4_service.disconnect(db, admin.id).model_dump(mode="json"))
