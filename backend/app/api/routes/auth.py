from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core import metrics
from app.core.audit_taxonomy import AuditEventType, AuditResult
from app.core.config import settings
from app.core.exceptions import AuthError
from app.core.rate_limit import ip_rate_limit, login_rate_limit
from app.core.request_security import client_ip, enforce_browser_origin
from app.core.security import create_token, verify_password
from app.database.session import get_db
from app.models.user import User
from app.models.tenant import Organization, OrganizationMembership, Store, StoreMembership
from app.schemas.auth import LoginRequest, UserOut
from app.schemas.common import ok
from app.services import auth_service
from app.services.audit_service import AuditService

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
        # Audit the failed attempt by user id when known — never the password,
        # never reveal via response timing/content whether the email exists.
        _audit_log.info("login failed", extra={"extra_fields": {
            "event": "login_failed", "user_id": user.id if user else None}})
        AuditService.record(
            db, event_type=AuditEventType.LOGIN_FAILED.value, actor_id=None,
            target_user_id=user.id if user else None,
            entity_type="user", entity_id=user.id if user else None,
            result=AuditResult.FAILURE, request=request,
        )
        db.commit()
        metrics.record_login(success=False)
        raise AuthError("البريد الإلكتروني أو كلمة المرور غير صحيحة.", "Invalid credentials.")

    _audit_log.info("login ok", extra={"extra_fields": {
        "event": "login_ok", "user_id": user.id}})
    AuditService.record(
        db, event_type=AuditEventType.LOGIN_SUCCEEDED.value, actor_id=user.id,
        entity_type="user", entity_id=user.id, result=AuditResult.SUCCESS, request=request,
    )
    metrics.record_login(success=True)
    raw_refresh, _ = auth_service.issue_session(
        db, user, ip=client_ip(request), user_agent=request.headers.get("user-agent")
    )
    user.last_login_at = func.now()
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
    if user.role == "admin":
        rows = db.execute(
            select(Organization, Store)
            .join(Store, Store.organization_id == Organization.id, isouter=True)
            .where(Organization.is_active.is_(True))
            .order_by(Organization.created_at, Store.created_at, Store.id)
        ).all()
        grouped: dict[int, tuple[Organization, list[Store]]] = {}
        for organization, store in rows:
            grouped.setdefault(organization.id, (organization, []))[1].append(store)
        return _payload_from_grouped(user, grouped, "global_admin")

    rows = db.execute(
        select(Organization, OrganizationMembership, Store, StoreMembership.role)
        .join(
            OrganizationMembership,
            OrganizationMembership.organization_id == Organization.id,
        )
        .join(Store, Store.organization_id == Organization.id)
        .join(
            StoreMembership,
            (StoreMembership.store_id == Store.id)
            & (StoreMembership.user_id == user.id),
        )
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active.is_(True),
            Organization.is_active.is_(True),
            Store.is_active.is_(True),
            StoreMembership.is_active.is_(True),
        )
        .order_by(
            OrganizationMembership.created_at,
            OrganizationMembership.id,
        )
    ).all()
    grouped: dict[int, tuple[Organization, list[Store]]] = {}
    roles: dict[int, str] = {}
    for organization, membership, store, store_role in rows:
        grouped.setdefault(organization.id, (organization, []))[1].append((store, store_role))
        roles[organization.id] = membership.role
    return _payload_from_grouped(user, grouped, roles)


def _payload_from_grouped(user: User, grouped, membership_roles) -> dict:
    organizations: list[dict] = []
    default_store_id: int | None = None
    for organization, stores in grouped.values():
        stores = [store for store in stores if store is not None]
        store_rows = [
            {
                **({"access_role": item[1]} if isinstance(item, tuple) else {"access_role": "admin"}),
                "id": (item[0] if isinstance(item, tuple) else item).id,
                "organization_id": organization.id,
                "name": (item[0] if isinstance(item, tuple) else item).name,
                "slug": (item[0] if isinstance(item, tuple) else item).slug,
                "domain": (item[0] if isinstance(item, tuple) else item).domain,
                "timezone": (item[0] if isinstance(item, tuple) else item).timezone,
                "currency": (item[0] if isinstance(item, tuple) else item).currency,
                "is_active": (item[0] if isinstance(item, tuple) else item).is_active,
                "created_at": (item[0] if isinstance(item, tuple) else item).created_at.isoformat(),
                "updated_at": (item[0] if isinstance(item, tuple) else item).updated_at.isoformat(),
            }
            for item in stores
        ]
        if default_store_id is None and stores:
            first = stores[0][0] if isinstance(stores[0], tuple) else stores[0]
            default_store_id = first.id
        organizations.append(
            {
                "id": organization.id,
                "name": organization.name,
                "slug": organization.slug,
                "is_active": organization.is_active,
                "membership_role": (
                    membership_roles if isinstance(membership_roles, str)
                    else membership_roles[organization.id]
                ),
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
