"""Central permission matrix for global, organization and store roles."""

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
