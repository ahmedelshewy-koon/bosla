from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import metrics
from app.core.config import settings
from app.core.exceptions import AuthError
from app.core.rate_limit import ip_rate_limit, login_rate_limit
from app.core.request_security import client_ip, enforce_browser_origin
from app.core.security import create_token, verify_password
from app.database.session import get_db
from app.models.user import User
from app.models.tenant import Organization, OrganizationMembership, Store
from app.schemas.auth import LoginRequest, UserOut
from app.schemas.common import ok
from app.services import auth_service

router = APIRouter()
_audit_log = logging.getLogger("bosla.auth")


def _set_refresh_cookie(response: Response, raw_token: str) -> None:
    response.set_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        value=raw_token,
        max_age=settings.REFRESH_TOKEN_EXPIRE_MINUTES * 60,
        path=settings.REFRESH_COOKIE_PATH,
        domain=settings.REFRESH_COOKIE_DOMAIN,
        secure=settings.refresh_cookie_secure,
        httponly=True,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )


def _clear_refresh_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        domain=settings.REFRESH_COOKIE_DOMAIN,
        secure=settings.refresh_cookie_secure,
        httponly=True,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )


def _refresh_cookie(request: Request) -> str | None:
    return request.cookies.get(settings.REFRESH_COOKIE_NAME)


@router.post("/login", dependencies=[Depends(login_rate_limit())])
def login(body: LoginRequest, request: Request, response: Response,
          db: Session = Depends(get_db)):
    email = body.email.strip().lower()
    user = db.execute(
        select(User).where(func.lower(User.email) == email)
    ).scalar_one_or_none()
    # One generic message for wrong email OR wrong password OR inactive account
    # so login never reveals whether an address exists.
    if not user or not verify_password(body.password, user.password_hash) or not user.is_active:
        # Audit the failed attempt by user id when known — never the password.
        _audit_log.info("login failed", extra={"extra_fields": {
            "event": "login_failed", "user_id": user.id if user else None}})
        metrics.record_login(success=False)
        raise AuthError("البريد الإلكتروني أو كلمة المرور غير صحيحة.", "Invalid credentials.")

    _audit_log.info("login ok", extra={"extra_fields": {
        "event": "login_ok", "user_id": user.id}})
    metrics.record_login(success=True)
    raw_refresh, _ = auth_service.issue_session(
        db, user, ip=client_ip(request), user_agent=request.headers.get("user-agent")
    )
    db.commit()
    _set_refresh_cookie(response, raw_refresh)
    return ok({
        "tokens": {
            "access_token": create_token(user.id, "access", {"role": user.role}),
            "token_type": "bearer",
        },
        "user": _user_payload(db, user),
    })


@router.post("/refresh", dependencies=[
    Depends(enforce_browser_origin),
    Depends(ip_rate_limit("refresh", "RATE_LIMIT_REFRESH_PER_MINUTE")),
])
def refresh(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = _refresh_cookie(request)
    if not raw:
        raise AuthError("انتهت صلاحية الجلسة. يرجى تسجيل الدخول مجددًا.",
                        "Session expired. Please sign in again.")
    new_raw, _, user = auth_service.rotate(
        db, raw, ip=client_ip(request), user_agent=request.headers.get("user-agent")
    )
    _set_refresh_cookie(response, new_raw)
    return ok({
        "access_token": create_token(user.id, "access", {"role": user.role}),
        "token_type": "bearer",
        "user": _user_payload(db, user),
    })


@router.post("/logout", dependencies=[Depends(enforce_browser_origin)])
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    raw = _refresh_cookie(request)
    if raw:
        auth_service.revoke_by_raw_token(db, raw)
    _clear_refresh_cookie(response)
    return ok({"message": "تم تسجيل الخروج."})


@router.post("/logout-all", dependencies=[Depends(enforce_browser_origin)])
def logout_all(response: Response, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    revoked = auth_service.revoke_all_for_user(db, user.id, reason="logout_all")
    _clear_refresh_cookie(response)
    return ok({"revoked_sessions": revoked})


def _user_payload(db: Session, user: User) -> dict:
    """Backward-compatible user payload enriched with active tenant access."""
    rows = db.execute(
        select(Organization, OrganizationMembership)
        .join(
            OrganizationMembership,
            OrganizationMembership.organization_id == Organization.id,
        )
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active.is_(True),
            Organization.is_active.is_(True),
        )
        .order_by(
            OrganizationMembership.created_at,
            OrganizationMembership.id,
        )
    ).all()
    organizations: list[dict] = []
    default_store_id: int | None = None
    for organization, membership in rows:
        stores = db.execute(
            select(Store)
            .where(
                Store.organization_id == organization.id,
                Store.is_active.is_(True),
            )
            .order_by(Store.created_at, Store.id)
        ).scalars().all()
        store_rows = [
            {
                "id": store.id,
                "organization_id": organization.id,
                "name": store.name,
                "slug": store.slug,
                "domain": store.domain,
                "timezone": store.timezone,
                "currency": store.currency,
                "is_active": store.is_active,
                "created_at": store.created_at.isoformat(),
                "updated_at": store.updated_at.isoformat(),
            }
            for store in stores
        ]
        if default_store_id is None and stores:
            default_store_id = stores[0].id
        organizations.append(
            {
                "id": organization.id,
                "name": organization.name,
                "slug": organization.slug,
                "is_active": organization.is_active,
                "membership_role": membership.role,
                "created_at": organization.created_at.isoformat(),
                "updated_at": organization.updated_at.isoformat(),
                "stores": store_rows,
            }
        )
    data = UserOut.model_validate(user).model_dump()
    data.update(
        {
            "organizations": organizations,
            "default_organization_id": (
                organizations[0]["id"] if organizations else None
            ),
            "default_store_id": default_store_id,
        }
    )
    return data


@router.get("/me")
def me(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Backward-compatible user payload enriched with active tenant access."""
    return ok(_user_payload(db, user))
