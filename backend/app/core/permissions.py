"""Central permission matrix for global, organization and store roles."""

from dataclasses import dataclass
from enum import StrEnum


class Permission(StrEnum):
    READ = "read"
    EXPORT = "export"
    UPLOAD = "upload"
    MANAGE_STORE = "manage_store"
    MANAGE_USERS = "manage_users"


STORE_ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    "viewer": frozenset({Permission.READ}),
    "analyst": frozenset({Permission.READ, Permission.EXPORT, Permission.UPLOAD}),
    "admin": frozenset(Permission),
}


def permits(*, global_role: str, organization_role: str | None,
            store_role: str | None, permission: Permission) -> bool:
    if global_role == "admin" or organization_role == "admin":
        return True
    return permission in STORE_ROLE_PERMISSIONS.get(store_role or "", frozenset())


# --------------------------------------------------------------------------- #
# Audit Trail & Security Alerts permission matrix (Phase 7, section 8).
#
# Unlike ``Permission`` above (per-store role), audit visibility is derived
# from *where* a user holds an admin role: Global Admin (User.role=="admin"),
# Organization Admin (OrganizationMembership.role=="admin"), or Store Admin
# (StoreMembership.role=="admin"). Analyst/Viewer roles are denied by default
# at every level, matching "any future access must use an explicit
# permission" — none is granted here.
# --------------------------------------------------------------------------- #
class AuditPermission(StrEnum):
    READ_GLOBAL = "audit.read.global"
    READ_ORGANIZATION = "audit.read.organization"
    READ_STORE = "audit.read.store"
    EXPORT = "audit.export"
    VIEW_SENSITIVE_CONTEXT = "audit.view_sensitive_context"
    SECURITY_ALERTS_READ = "security_alerts.read"
    SECURITY_ALERTS_MANAGE = "security_alerts.manage"


@dataclass(frozen=True)
class AuditScope:
    """A user's backend-resolved audit visibility. Never trust an equivalent
    value supplied by the frontend — this is always recomputed server-side."""

    is_global_admin: bool
    organization_ids: frozenset[int]  # organizations this user administers
    store_ids: frozenset[int]  # stores this user administers directly

    @property
    def denied(self) -> bool:
        return not (self.is_global_admin or self.organization_ids or self.store_ids)


def audit_permissions_for(scope: AuditScope) -> frozenset[AuditPermission]:
    if scope.denied:
        return frozenset()
    if scope.is_global_admin:
        return frozenset(AuditPermission)
    perms: set[AuditPermission] = set()
    if scope.organization_ids:
        perms |= {AuditPermission.READ_ORGANIZATION, AuditPermission.EXPORT,
                  AuditPermission.SECURITY_ALERTS_READ, AuditPermission.SECURITY_ALERTS_MANAGE}
    if scope.store_ids:
        perms |= {AuditPermission.READ_STORE, AuditPermission.EXPORT,
                  AuditPermission.SECURITY_ALERTS_READ, AuditPermission.SECURITY_ALERTS_MANAGE}
    return frozenset(perms)
