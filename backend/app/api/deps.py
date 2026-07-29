"""Auth / RBAC dependencies."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import jwt
from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import UserRole
from app.core.exceptions import AuthError, ForbiddenError
from app.core.security import decode_token
from app.database.session import get_db
from app.models.user import User
from app.models.tenant import Organization, OrganizationMembership, Store


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise AuthError("مطلوب تسجيل الدخول.", "Authentication required.")
    token = authorization.split(" ", 1)[1].strip()
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        raise AuthError("انتهت صلاحية الجلسة أو الرمز غير صالح.", "Invalid or expired token.")
    if payload.get("type") != "access":
        raise AuthError("رمز الوصول غير صالح.", "Invalid access token.")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise AuthError("الحساب غير موجود أو غير مفعل.", "User not found or inactive.")
    return user


def require_roles(*roles: UserRole) -> Callable:
    allowed = {r.value for r in roles}

    def checker(user: User = Depends(get_current_user)) -> User:
        if user.role not in allowed and user.role != UserRole.ADMIN.value:
            raise ForbiddenError("لا تملك صلاحية تنفيذ هذا الإجراء.", "Insufficient permissions.")
        return user

    return checker


# Convenience dependencies.
require_admin = require_roles(UserRole.ADMIN)
# Import-compatible alias for existing write routes. The application now has
# two access levels: admins can write; all other accounts are read-only.
require_analyst = require_roles(UserRole.ADMIN)
require_viewer = require_roles(UserRole.ADMIN, UserRole.ANALYST, UserRole.VIEWER)


@dataclass(frozen=True)
class TenantContext:
    """Request-local, backend-verified tenant selection."""

    organization: Organization
    membership: OrganizationMembership
    user: User
    store: Store | None = None


def _tenant_not_found() -> None:
    # A uniform 404 prevents callers from enumerating tenant identifiers.
    from app.core.exceptions import NotFoundError

    raise NotFoundError(
        "المنظمة أو المورد المطلوب غير موجود.",
        "The requested tenant resource was not found.",
    )


def get_tenant_context(
    organization_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TenantContext:
    organization = db.get(Organization, organization_id)
    if organization is None or not organization.is_active:
        _tenant_not_found()
    membership = db.execute(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if membership is None:
        _tenant_not_found()
    return TenantContext(
        organization=organization, membership=membership, user=user
    )


def get_tenant_management_context(
    organization_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> TenantContext:
    """Allow an organization admin to reactivate an inactive organization."""
    organization = db.get(Organization, organization_id)
    if organization is None:
        _tenant_not_found()
    membership = db.execute(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == organization_id,
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if membership is None:
        _tenant_not_found()
    return TenantContext(
        organization=organization, membership=membership, user=user
    )


def require_tenant_admin(
    context: TenantContext = Depends(get_tenant_context),
) -> TenantContext:
    if context.membership.role != UserRole.ADMIN.value:
        raise ForbiddenError(
            "لا تملك صلاحية إدارة هذه المنظمة.",
            "Tenant administrator permission is required.",
        )
    return context


def require_tenant_management_admin(
    context: TenantContext = Depends(get_tenant_management_context),
) -> TenantContext:
    if context.membership.role != UserRole.ADMIN.value:
        raise ForbiddenError(
            "لا تملك صلاحية إدارة هذه المنظمة.",
            "Tenant administrator permission is required.",
        )
    return context


def get_store_tenant_context(
    organization_id: int,
    store_id: int,
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> TenantContext:
    store = db.execute(
        select(Store).where(
            Store.id == store_id,
            Store.organization_id == organization_id,
            Store.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if store is None:
        _tenant_not_found()
    return TenantContext(
        organization=context.organization,
        membership=context.membership,
        user=context.user,
        store=store,
    )


def require_store_tenant_admin(
    context: TenantContext = Depends(get_store_tenant_context),
) -> TenantContext:
    if context.membership.role != UserRole.ADMIN.value:
        raise ForbiddenError(
            "لا تملك صلاحية إدارة هذا المتجر.",
            "Tenant administrator permission is required.",
        )
    return context
