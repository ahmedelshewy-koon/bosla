"""Audit Trail / Security Alerts authorization dependencies.

Resolves a user's ``AuditScope`` purely from backend-verified role data —
never from client-supplied organization/store identifiers — so a request can
only ever *narrow* what it sees, never broaden it (Phase 7, sections 1 & 8).
"""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.constants import UserRole
from app.core.exceptions import ForbiddenError
from app.core.permissions import AuditPermission, AuditScope, audit_permissions_for
from app.database.session import get_db
from app.models.tenant import OrganizationMembership, StoreMembership
from app.models.user import User


@dataclass(frozen=True)
class AuditContext:
    user: User
    scope: AuditScope
    permissions: frozenset[AuditPermission]

    def can(self, permission: AuditPermission) -> bool:
        return permission in self.permissions


def resolve_audit_scope(db: Session, user: User) -> AuditScope:
    if user.role == UserRole.ADMIN.value:
        return AuditScope(is_global_admin=True, organization_ids=frozenset(), store_ids=frozenset())
    org_ids = frozenset(db.execute(
        select(OrganizationMembership.organization_id).where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.role == "admin",
            OrganizationMembership.is_active.is_(True),
        )
    ).scalars())
    store_ids = frozenset(db.execute(
        select(StoreMembership.store_id).where(
            StoreMembership.user_id == user.id,
            StoreMembership.role == "admin",
            StoreMembership.is_active.is_(True),
        )
    ).scalars())
    return AuditScope(is_global_admin=False, organization_ids=org_ids, store_ids=store_ids)


def get_audit_context(
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> AuditContext:
    scope = resolve_audit_scope(db, user)
    permissions = audit_permissions_for(scope)
    if not permissions:
        raise ForbiddenError(
            "لا تملك صلاحية الوصول إلى سجل التدقيق.",
            "You do not have permission to access the Audit Trail.",
        )
    return AuditContext(user=user, scope=scope, permissions=permissions)


def require_audit_export(context: AuditContext = Depends(get_audit_context)) -> AuditContext:
    if not context.can(AuditPermission.EXPORT):
        raise ForbiddenError(
            "لا تملك صلاحية تصدير سجل التدقيق.", "You do not have permission to export the Audit Trail."
        )
    return context


def require_security_alerts_read(context: AuditContext = Depends(get_audit_context)) -> AuditContext:
    if not context.can(AuditPermission.SECURITY_ALERTS_READ):
        raise ForbiddenError(
            "لا تملك صلاحية عرض التنبيهات الأمنية.", "You do not have permission to view security alerts."
        )
    return context


def require_security_alerts_manage(context: AuditContext = Depends(get_audit_context)) -> AuditContext:
    if not context.can(AuditPermission.SECURITY_ALERTS_MANAGE):
        raise ForbiddenError(
            "لا تملك صلاحية إدارة التنبيهات الأمنية.", "You do not have permission to manage security alerts."
        )
    return context
