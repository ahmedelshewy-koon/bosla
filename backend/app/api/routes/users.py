"""Admin user management (Track G): CRUD, password reset, session revocation.

Every endpoint is admin-only. Safety rails:
- an admin cannot deactivate their own account;
- the last active admin can be neither deactivated nor demoted;
- role changes / deactivations / password resets revoke the target's sessions.

Responses only ever contain safe user fields — never ``password_hash`` and
never token material.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import require_admin
from app.core.constants import UserRole
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.rate_limit import user_rate_limit
from app.database.session import get_db
from app.models.audit_log import AuditLog
from app.models.user import User
from app.schemas.common import ok
from app.schemas.users import PasswordResetRequest, UserCreateRequest, UserUpdateRequest
from app.core.security import hash_password
from app.services import auth_service

router = APIRouter()

_admin_rate_limit = Depends(
    user_rate_limit("admin_actions", "RATE_LIMIT_ADMIN_ACTIONS_PER_MINUTE")
)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _user_row(u: User) -> dict:
    return {
        "id": u.id,
        "name": u.name,
        "email": u.email,
        "role": u.role,
        "is_active": u.is_active,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


def _normalize_email(email: str) -> str:
    email = (email or "").strip().lower()
    if not email or "@" not in email or " " in email:
        raise ValidationAppError(
            "البريد الإلكتروني غير صالح.", "Invalid email address."
        )
    return email


def _validate_role(role: str) -> str:
    values = {UserRole.ADMIN.value, UserRole.VIEWER.value}
    if role not in values:
        raise ValidationAppError(
            "الدور المحدد غير صالح.",
            "Invalid role.",
            details={"allowed": sorted(values)},
        )
    return role


def _validate_password(password: str) -> str:
    if (
        len(password) < 8
        or not any(c.isalpha() for c in password)
        or not any(c.isdigit() for c in password)
    ):
        raise ValidationAppError(
            "كلمة المرور يجب أن تكون 8 أحرف على الأقل وتحتوي على حرف ورقم.",
            "Password must be at least 8 characters and contain a letter and a digit.",
        )
    return password


def _ensure_email_unique(db: Session, email: str, *, exclude_id: int | None = None) -> None:
    stmt = select(User.id).where(func.lower(User.email) == email)
    if exclude_id is not None:
        stmt = stmt.where(User.id != exclude_id)
    if db.execute(stmt).scalar_one_or_none() is not None:
        raise ValidationAppError(
            "البريد الإلكتروني مستخدم بالفعل.", "Email is already in use."
        )


def _get_target(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise NotFoundError("المستخدم غير موجود.", "User not found.")
    return user


def _other_active_admins(db: Session, exclude_id: int) -> int:
    return db.execute(
        select(func.count())
        .select_from(User)
        .where(
            User.role == UserRole.ADMIN.value,
            User.is_active.is_(True),
            User.id != exclude_id,
        )
    ).scalar_one()


def _audit(db: Session, actor_id: int, action: str, target_id: int | None,
           meta: dict | None = None) -> None:
    db.add(AuditLog(user_id=actor_id, action=action, entity_type="user",
                    entity_id=target_id, audit_metadata=meta or {}))


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #
@router.get("")
def list_users(
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=100),
    q: str | None = Query(None),
    role: str | None = Query(None),
    is_active: bool | None = Query(None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    conditions = []
    if q:
        needle = f"%{q.strip().lower()}%"
        conditions.append(or_(
            func.lower(User.name).like(needle),
            func.lower(User.email).like(needle),
        ))
    if role:
        conditions.append(User.role == _validate_role(role))
    if is_active is not None:
        conditions.append(User.is_active.is_(is_active))

    total = db.execute(
        select(func.count()).select_from(User).where(*conditions)
    ).scalar_one()
    active_total = db.execute(
        select(func.count()).select_from(User).where(User.is_active.is_(True))
    ).scalar_one()
    admin_total = db.execute(
        select(func.count()).select_from(User).where(User.role == UserRole.ADMIN.value)
    ).scalar_one()
    rows = db.execute(
        select(User).where(*conditions).order_by(User.created_at.desc(), User.id.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return ok({
        "items": [_user_row(u) for u in rows],
        "total": total,
        "active_total": active_total,
        "admin_total": admin_total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
    })


@router.post("", dependencies=[_admin_rate_limit])
def create_user(body: UserCreateRequest, db: Session = Depends(get_db),
                admin: User = Depends(require_admin)):
    name = body.name.strip()
    if not name:
        raise ValidationAppError("الاسم مطلوب.", "Name is required.")
    email = _normalize_email(body.email)
    _ensure_email_unique(db, email)
    role = _validate_role(body.role)
    _validate_password(body.password)

    user = User(
        name=name,
        email=email,
        password_hash=hash_password(body.password),
        role=role,
        is_active=body.is_active,
    )
    db.add(user)
    db.flush()
    _audit(db, admin.id, "users.create", user.id,
           {"email": email, "role": role, "is_active": body.is_active})
    db.commit()
    return ok(_user_row(user))


@router.patch("/{user_id}", dependencies=[_admin_rate_limit])
def update_user(user_id: int, body: UserUpdateRequest, db: Session = Depends(get_db),
                admin: User = Depends(require_admin)):
    target = _get_target(db, user_id)
    changes: dict = {}

    deactivating = body.is_active is False and target.is_active
    demoting = (
        body.role is not None
        and target.role == UserRole.ADMIN.value
        and body.role != UserRole.ADMIN.value
    )

    if deactivating and target.id == admin.id:
        raise ValidationAppError(
            "لا يمكنك إلغاء تفعيل حسابك الخاص.",
            "You cannot deactivate your own account.",
        )
    if (deactivating or demoting) and target.role == UserRole.ADMIN.value \
            and target.is_active and _other_active_admins(db, target.id) == 0:
        raise ValidationAppError(
            "لا يمكن إلغاء تفعيل أو تخفيض صلاحية آخر مسؤول نشط.",
            "Cannot deactivate or demote the last active admin.",
        )

    if body.name is not None:
        name = body.name.strip()
        if not name:
            raise ValidationAppError("الاسم مطلوب.", "Name is required.")
        if name != target.name:
            changes["name"] = name
            target.name = name
    if body.email is not None:
        email = _normalize_email(body.email)
        if email != target.email:
            _ensure_email_unique(db, email, exclude_id=target.id)
            changes["email"] = email
            target.email = email
    role_changed = False
    if body.role is not None:
        role = _validate_role(body.role)
        if role != target.role:
            changes["role"] = role
            target.role = role
            role_changed = True
    if body.is_active is not None and body.is_active != target.is_active:
        changes["is_active"] = body.is_active
        target.is_active = body.is_active

    _audit(db, admin.id, "users.update", target.id, {"changes": changes})
    if role_changed or deactivating:
        # Session revocation commits (and therefore persists the field changes
        # and the audit row queued above in the same transaction).
        auth_service.revoke_all_for_user(
            db, target.id, actor_id=admin.id, reason="admin_update"
        )
    else:
        db.commit()
    return ok(_user_row(target))


@router.post("/{user_id}/reset-password", dependencies=[_admin_rate_limit])
def reset_password(user_id: int, body: PasswordResetRequest,
                   db: Session = Depends(get_db),
                   admin: User = Depends(require_admin)):
    target = _get_target(db, user_id)
    _validate_password(body.password)
    target.password_hash = hash_password(body.password)
    _audit(db, admin.id, "users.reset_password", target.id, {})
    revoked = auth_service.revoke_all_for_user(
        db, target.id, actor_id=admin.id, reason="password_reset"
    )
    return ok({"reset": True, "revoked_sessions": revoked})


@router.post("/{user_id}/revoke-sessions", dependencies=[_admin_rate_limit])
def revoke_sessions(user_id: int, db: Session = Depends(get_db),
                    admin: User = Depends(require_admin)):
    target = _get_target(db, user_id)
    _audit(db, admin.id, "users.revoke_sessions", target.id, {})
    revoked = auth_service.revoke_all_for_user(
        db, target.id, actor_id=admin.id, reason="admin_revoke"
    )
    return ok({"revoked_sessions": revoked})


@router.get("/{user_id}/sessions")
def sessions(user_id: int, db: Session = Depends(get_db),
             admin: User = Depends(require_admin)):
    target = _get_target(db, user_id)
    return ok({"user_id": target.id, "sessions": auth_service.list_sessions(db, target.id)})
