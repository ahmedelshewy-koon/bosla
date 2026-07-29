"""Auth / RBAC dependencies."""

from __future__ import annotations

from collections.abc import Callable

import jwt
from fastapi import Depends, Header
from sqlalchemy.orm import Session

from app.core.constants import UserRole
from app.core.exceptions import AuthError, ForbiddenError
from app.core.security import decode_token
from app.database.session import get_db
from app.models.user import User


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
