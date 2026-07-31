"""Auth / RBAC dependencies."""

from __future__ import annotations

from collections.abc import AsyncGenerator, Callable
from dataclasses import dataclass

import jwt
from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit_taxonomy import AuditEventType, AuditResult
from app.core.constants import UserRole
from app.core.exceptions import AuthError, ForbiddenError
from app.core.security import decode_token
from app.database.session import get_db
from app.models.user import User
from app.core.store_scope import reset_store_id, set_store_id
from app.models.tenant import Organization, OrganizationMembership, Store, StoreMembership
from app.services.audit_service import AuditService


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
    membership: OrganizationMembership | None
    user: User
    store: Store | None = None


def _tenant_not_found() -> None:
    # A uniform 404 prevents callers from enumerating tenant identifiers.
    from app.core.exceptions import NotFoundError

    raise NotFoundError(
        "المنظمة أو المورد المطلوب غير موجود.",
        "The requested tenant resource was not found.",
    )


def _audit_global_store_access(db: Session, user: User, store: Store) -> None:
    if user.role == UserRole.ADMIN.value:
        AuditService.record(
            db, event_type=AuditEventType.ADMIN_STORE_ACCESS.value, actor_id=user.id,
            organization_id=store.organization_id, store_id=store.id,
            entity_type="store", entity_id=store.id, result=AuditResult.SUCCESS,
        )
        db.commit()


def _audit_permission_denied(
    db: Session, user: User, *, organization_id: int | None = None, store_id: int | None = None,
    reason: str,
) -> None:
    AuditService.record(
        db, event_type=AuditEventType.PERMISSION_DENIED.value, actor_id=user.id,
        organization_id=organization_id, store_id=store_id,
        entity_type="permission", result=AuditResult.BLOCKED, metadata={"reason": reason},
    )
    db.commit()


def _audit_cross_scope_blocked(
    db: Session, user: User, *, organization_id: int | None = None, store_id: int | None = None,
    reason: str,
) -> None:
    AuditService.record(
        db, event_type=AuditEventType.CROSS_SCOPE_ACCESS_BLOCKED.value, actor_id=user.id,
        organization_id=organization_id, store_id=store_id,
        entity_type="tenant_scope", result=AuditResult.BLOCKED, metadata={"reason": reason},
    )
    db.commit()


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
    if membership is None and user.role != UserRole.ADMIN.value:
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
    if membership is None and user.role != UserRole.ADMIN.value:
        _tenant_not_found()
    return TenantContext(
        organization=organization, membership=membership, user=user
    )


def require_tenant_admin(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
) -> TenantContext:
    if context.user.role != UserRole.ADMIN.value and (
        context.membership is None or context.membership.role != UserRole.ADMIN.value
    ):
        _audit_permission_denied(
            db, context.user, organization_id=context.organization.id,
            reason="organization_admin_required",
        )
        raise ForbiddenError(
            "لا تملك صلاحية إدارة هذه المنظمة.",
            "Tenant administrator permission is required.",
        )
    return context


def require_tenant_management_admin(
    context: TenantContext = Depends(get_tenant_management_context),
) -> TenantContext:
    if context.user.role != UserRole.ADMIN.value and (
        context.membership is None or context.membership.role != UserRole.ADMIN.value
    ):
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
    _audit_global_store_access(db, context.user, store)
    if context.user.role != UserRole.ADMIN.value:
        permission = db.execute(
            select(StoreMembership).where(
                StoreMembership.store_id == store.id,
                StoreMembership.user_id == context.user.id,
                StoreMembership.is_active.is_(True),
            )
        ).scalar_one_or_none()
        if permission is None and (
            context.membership is None or context.membership.role != UserRole.ADMIN.value
        ):
            _audit_cross_scope_blocked(
                db, context.user, organization_id=organization_id, store_id=store_id,
                reason="store_not_granted",
            )
            _tenant_not_found()
    return TenantContext(
        organization=context.organization,
        membership=context.membership,
        user=context.user,
        store=store,
    )


def get_store_management_context(
    organization_id: int,
    store_id: int,
    context: TenantContext = Depends(get_tenant_management_context),
    db: Session = Depends(get_db),
) -> TenantContext:
    """Resolve active or inactive stores for authorized management actions."""
    store = db.execute(select(Store).where(
        Store.id == store_id, Store.organization_id == organization_id
    )).scalar_one_or_none()
    if store is None:
        _tenant_not_found()
    return TenantContext(organization=context.organization, membership=context.membership,
                         user=context.user, store=store)


def require_store_tenant_admin(
    context: TenantContext = Depends(get_store_management_context),
    db: Session = Depends(get_db),
) -> TenantContext:
    store_role = db.execute(select(StoreMembership.role).where(
        StoreMembership.store_id == context.store.id,
        StoreMembership.user_id == context.user.id,
        StoreMembership.is_active.is_(True),
    )).scalar_one_or_none()
    if context.user.role != UserRole.ADMIN.value and (
        context.membership is None or context.membership.role != UserRole.ADMIN.value
    ) and store_role != UserRole.ADMIN.value:
        _audit_permission_denied(
            db, context.user, organization_id=context.organization.id, store_id=context.store.id,
            reason="store_admin_required",
        )
        raise ForbiddenError(
            "لا تملك صلاحية إدارة هذا المتجر.",
            "Tenant administrator permission is required.",
        )
    return context


async def get_request_store_context(
    x_organization_id: int | None = Header(
        default=None, alias="X-Organization-ID"
    ),
    x_store_id: int | None = Header(default=None, alias="X-Store-ID"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AsyncGenerator[TenantContext, None]:
    """Resolve and retain the verified Store for one data request.

    Older clients may omit both headers; in that case the first active store in
    the user's first active membership is selected. Supplying only one header,
    or mismatched identifiers, fails with the same non-enumerating 404.
    """
    if (x_organization_id is None) != (x_store_id is None):
        _tenant_not_found()

    if user.role == UserRole.ADMIN.value and x_organization_id is None:
        row = db.execute(
            select(Organization, Store)
            .join(Store, Store.organization_id == Organization.id)
            .where(Organization.is_active.is_(True), Store.is_active.is_(True))
            .order_by(Organization.created_at, Store.created_at, Store.id)
        ).first()
        row = (row[0], None, row[1]) if row else None
    elif user.role == UserRole.ADMIN.value:
        row = db.execute(
            select(Organization, Store)
            .join(Store, Store.organization_id == Organization.id)
            .where(
                Organization.id == x_organization_id,
                Store.id == x_store_id,
                Organization.is_active.is_(True),
                Store.is_active.is_(True),
            )
        ).first()
        row = (row[0], None, row[1]) if row else None
    elif x_organization_id is None:
        row = db.execute(
            select(Organization, OrganizationMembership, Store)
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
                Store.created_at,
                Store.id,
            )
        ).first()
    else:
        row = db.execute(
            select(Organization, OrganizationMembership, Store)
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
                Organization.id == x_organization_id,
                Store.id == x_store_id,
                Store.organization_id == x_organization_id,
                OrganizationMembership.user_id == user.id,
                OrganizationMembership.is_active.is_(True),
                Organization.is_active.is_(True),
                Store.is_active.is_(True),
                StoreMembership.is_active.is_(True),
            )
        ).first()
    if row is None:
        if x_organization_id is not None:
            # An explicit header selection outside the user's granted access —
            # distinct from the "no store selected yet" empty state above.
            _audit_cross_scope_blocked(
                db, user, organization_id=x_organization_id, store_id=x_store_id,
                reason="header_scope_not_granted",
            )
        _tenant_not_found()
    organization, membership, store = row
    _audit_global_store_access(db, user, store)
    context = TenantContext(
        organization=organization,
        membership=membership,
        user=user,
        store=store,
    )
    token = set_store_id(store.id)
    try:
        yield context
    finally:
        reset_store_id(token)


def require_store_writer(
    context: TenantContext = Depends(get_request_store_context),
    db: Session = Depends(get_db),
) -> User:
    if context.user.role == UserRole.ADMIN.value:
        return context.user
    if context.membership is not None and context.membership.role == UserRole.ADMIN.value:
        return context.user
    permission = db.execute(
        select(StoreMembership.role).where(
            StoreMembership.store_id == context.store.id,
            StoreMembership.user_id == context.user.id,
            StoreMembership.is_active.is_(True),
        )
    ).scalar_one_or_none()
    if permission not in (UserRole.ADMIN.value, UserRole.ANALYST.value):
        _audit_permission_denied(
            db, context.user, organization_id=context.organization.id, store_id=context.store.id,
            reason="store_write_required",
        )
        raise ForbiddenError(
            "لا تملك صلاحية تعديل بيانات هذا المتجر.",
            "Tenant administrator permission is required for this operation.",
        )
    return context.user


def require_store_admin(
    context: TenantContext = Depends(get_request_store_context),
    db: Session = Depends(get_db),
) -> User:
    if context.user.role == UserRole.ADMIN.value or (
        context.membership is not None and context.membership.role == UserRole.ADMIN.value
    ):
        return context.user
    role = db.execute(select(StoreMembership.role).where(
        StoreMembership.store_id == context.store.id,
        StoreMembership.user_id == context.user.id,
        StoreMembership.is_active.is_(True),
    )).scalar_one_or_none()
    if role != UserRole.ADMIN.value:
        _audit_permission_denied(
            db, context.user, organization_id=context.organization.id, store_id=context.store.id,
            reason="store_admin_required",
        )
        raise ForbiddenError("تحتاج إلى صلاحية مدير المتجر.", "Store administrator permission is required.")
    return context.user


def require_store_exporter(
    context: TenantContext = Depends(get_request_store_context),
    db: Session = Depends(get_db),
) -> User:
    if context.user.role == UserRole.ADMIN.value or (
        context.membership is not None and context.membership.role == UserRole.ADMIN.value
    ):
        return context.user
    role = db.execute(select(StoreMembership.role).where(
        StoreMembership.store_id == context.store.id,
        StoreMembership.user_id == context.user.id,
        StoreMembership.is_active.is_(True),
    )).scalar_one_or_none()
    if role not in (UserRole.ADMIN.value, UserRole.ANALYST.value):
        _audit_permission_denied(
            db, context.user, organization_id=context.organization.id, store_id=context.store.id,
            reason="store_export_required",
        )
        raise ForbiddenError("لا تملك صلاحية التصدير.", "Export permission is required.")
    return context.user
