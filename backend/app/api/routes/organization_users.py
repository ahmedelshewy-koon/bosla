"""Organization-scoped user directory and atomic store grants."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, require_tenant_admin
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.security import hash_password
from app.database.session import get_db
from app.models.audit_log import AuditLog
from app.models.refresh_session import RefreshSession
from app.models.tenant import OrganizationMembership, Store, StoreMembership
from app.models.user import User
from app.schemas.common import ok
from app.schemas.organization_users import OrganizationUserCreate, OrganizationUserUpdate

router = APIRouter()
STORE_ROLES = {"admin", "analyst", "viewer"}
ORG_ROLES = {"admin", "viewer"}


def _email(value: str) -> str:
    value = value.strip().lower()
    if "@" not in value or " " in value:
        raise ValidationAppError("البريد الإلكتروني غير صالح.", "Invalid email address.")
    return value


def _validate_grants(db: Session, organization_id: int, grants) -> dict[int, str]:
    result = {grant.store_id: grant.role for grant in grants}
    if len(result) != len(grants) or any(role not in STORE_ROLES for role in result.values()):
        raise ValidationAppError("صلاحيات المتاجر غير صالحة.", "Invalid store permissions.")
    valid = set(db.execute(
        select(Store.id).where(Store.organization_id == organization_id, Store.id.in_(result))
    ).scalars())
    if valid != set(result):
        raise ValidationAppError("أحد المتاجر لا يتبع هذه المنظمة.", "A store does not belong to this organization.")
    return result


def _audit(db, actor, action, target, metadata):
    db.add(AuditLog(user_id=actor, action=action, entity_type="organization_user",
                    entity_id=target, audit_metadata=metadata))


@router.get("")
def list_organization_users(
    page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
    q: str | None = None, role: str | None = None, status: str | None = None,
    store_id: int | None = None,
    context: TenantContext = Depends(require_tenant_admin),
    db: Session = Depends(get_db),
):
    conditions = [OrganizationMembership.organization_id == context.organization.id]
    if q:
        needle = f"%{q.strip().lower()}%"
        conditions.append(or_(func.lower(User.name).like(needle), func.lower(User.email).like(needle)))
    if role in ORG_ROLES:
        conditions.append(OrganizationMembership.role == role)
    if status == "active":
        conditions.append(OrganizationMembership.is_active.is_(True))
    elif status == "inactive":
        conditions.append(OrganizationMembership.is_active.is_(False))
    if store_id:
        conditions.append(StoreMembership.store_id == store_id)

    base = select(OrganizationMembership.id).join(User, User.id == OrganizationMembership.user_id)
    if store_id:
        base = base.join(StoreMembership, (StoreMembership.user_id == User.id) & StoreMembership.is_active.is_(True))
    total = db.execute(select(func.count()).select_from(base.where(*conditions).subquery())).scalar_one()
    membership_query = (
        select(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
    )
    if store_id:
        membership_query = membership_query.join(
            StoreMembership,
            (StoreMembership.user_id == User.id) & StoreMembership.is_active.is_(True),
        )
    memberships = db.execute(
        membership_query.where(*conditions)
        .order_by(User.name, User.id)
        .offset((page - 1) * page_size).limit(page_size)
    ).all()
    user_ids = [user.id for _, user in memberships]
    grants = db.execute(
        select(StoreMembership, Store).join(Store, Store.id == StoreMembership.store_id)
        .where(StoreMembership.user_id.in_(user_ids), Store.organization_id == context.organization.id)
        .order_by(Store.name)
    ).all() if user_ids else []
    grants_by_user: dict[int, list[dict]] = {uid: [] for uid in user_ids}
    for grant, store in grants:
        grants_by_user[grant.user_id].append({
            "store_id": store.id, "store_name": store.name, "role": grant.role,
            "is_active": grant.is_active,
        })
    creators = {u.id: u.name for u in db.execute(
        select(User).where(User.id.in_([u.created_by_id for _, u in memberships if u.created_by_id]))
    ).scalars()} if memberships else {}
    items = [{
        "membership_id": membership.id, "id": user.id, "name": user.name,
        "email": user.email, "status": "active" if membership.is_active and user.is_active else "inactive",
        "admin_type": "global" if user.role == "admin" else ("organization" if membership.role == "admin" else "none"),
        "organization_role": membership.role, "stores": grants_by_user[user.id],
        "last_login_at": user.last_login_at, "created_at": user.created_at,
        "added_by": creators.get(user.created_by_id),
        "invite_status": "accepted" if user.last_login_at else "not_created",
    } for membership, user in memberships]
    return ok({"items": items, "total": total, "page": page, "page_size": page_size,
               "pages": (total + page_size - 1) // page_size})


@router.post("")
def add_organization_user(
    body: OrganizationUserCreate,
    context: TenantContext = Depends(require_tenant_admin),
    db: Session = Depends(get_db),
):
    if body.organization_role not in ORG_ROLES:
        raise ValidationAppError("دور المنظمة غير صالح.", "Invalid organization role.")
    grants = _validate_grants(db, context.organization.id, body.stores)
    email = _email(body.email)
    user = db.execute(select(User).where(func.lower(User.email) == email)).scalar_one_or_none()
    created = user is None
    if created:
        user = User(name=body.name.strip(), email=email,
                    password_hash=hash_password(secrets.token_urlsafe(48)),
                    role="viewer", is_active=False, created_by_id=context.user.id)
        db.add(user)
        db.flush()
    membership = db.execute(select(OrganizationMembership).where(
        OrganizationMembership.organization_id == context.organization.id,
        OrganizationMembership.user_id == user.id,
    )).scalar_one_or_none()
    if membership and membership.is_active:
        raise ValidationAppError("المستخدم عضو بالفعل في هذه المنظمة.", "User is already a member.")
    if membership:
        membership.is_active = True
        membership.role = body.organization_role
    else:
        membership = OrganizationMembership(organization_id=context.organization.id,
            user_id=user.id, role=body.organization_role, is_active=True)
        db.add(membership)
    existing_grants = {grant.store_id: grant for grant in db.execute(
        select(StoreMembership).join(Store).where(
            Store.organization_id == context.organization.id,
            StoreMembership.user_id == user.id,
        )
    ).scalars()}
    for store_id, grant_role in grants.items():
        grant = existing_grants.get(store_id)
        if grant:
            grant.role, grant.is_active, grant.granted_by_id = grant_role, True, context.user.id
        else:
            db.add(StoreMembership(store_id=store_id, user_id=user.id, role=grant_role,
                                   is_active=True, granted_by_id=context.user.id))
    if created:
        _audit(db, context.user.id, "user_created", user.id,
               {"organization_id": context.organization.id, "email": email})
    _audit(db, context.user.id, "membership_added", user.id,
           {"organization_id": context.organization.id, "stores": grants})
    db.commit()
    return ok({"id": user.id, "created": created, "invite_status": "not_created"})


@router.put("/{user_id}")
def update_organization_user(
    user_id: int, body: OrganizationUserUpdate,
    context: TenantContext = Depends(require_tenant_admin),
    db: Session = Depends(get_db),
):
    membership = db.execute(select(OrganizationMembership).where(
        OrganizationMembership.organization_id == context.organization.id,
        OrganizationMembership.user_id == user_id,
    )).scalar_one_or_none()
    if membership is None:
        raise NotFoundError("المستخدم غير موجود في المنظمة.", "Organization user not found.")
    if user_id == context.user.id and (
        (body.organization_role is not None and body.organization_role != membership.role)
        or body.stores is not None or body.is_active is False
    ):
        raise ValidationAppError("لا يمكنك تعديل صلاحياتك بنفسك.", "You cannot change your own permissions.")
    if body.organization_role is not None and body.organization_role not in ORG_ROLES:
        raise ValidationAppError("دور المنظمة غير صالح.", "Invalid organization role.")
    removing_org_admin = membership.role == "admin" and membership.is_active and (
        body.organization_role == "viewer" or body.is_active is False)
    if removing_org_admin:
        count = db.execute(select(func.count()).select_from(OrganizationMembership).where(
            OrganizationMembership.organization_id == context.organization.id,
            OrganizationMembership.role == "admin", OrganizationMembership.is_active.is_(True)
        )).scalar_one()
        if count <= 1:
            raise ValidationAppError("لا يمكن إزالة آخر مدير للمنظمة.", "Cannot remove the last organization admin.")
    if body.organization_role is not None:
        membership.role = body.organization_role
    if body.is_active is not None:
        membership.is_active = body.is_active
    new_grants = _validate_grants(db, context.organization.id, body.stores) if body.stores is not None else None
    if new_grants is not None:
        current = {g.store_id: g for g in db.execute(
            select(StoreMembership).join(Store).where(
                Store.organization_id == context.organization.id, StoreMembership.user_id == user_id
            )
        ).scalars()}
        for store_id, grant in current.items():
            if grant.role == "admin" and grant.is_active and (
                store_id not in new_grants or new_grants[store_id] != "admin"
            ):
                admins = db.execute(select(func.count()).select_from(StoreMembership).where(
                    StoreMembership.store_id == store_id, StoreMembership.role == "admin",
                    StoreMembership.is_active.is_(True)
                )).scalar_one()
                if admins <= 1:
                    raise ValidationAppError("لا يمكن إزالة آخر مدير للمتجر.", "Cannot remove the last store admin.")
        for store_id, role in new_grants.items():
            grant = current.get(store_id)
            if grant:
                grant.role, grant.is_active, grant.granted_by_id = role, True, context.user.id
            else:
                db.add(StoreMembership(store_id=store_id, user_id=user_id, role=role,
                                       is_active=True, granted_by_id=context.user.id))
        for store_id, grant in current.items():
            if store_id not in new_grants:
                grant.is_active = False
    db.execute(update(RefreshSession).where(
        RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None)
    ).values(revoked_at=datetime.now(timezone.utc)))
    action = "membership_role_changed"
    if body.is_active is False:
        action = "membership_deactivated"
    elif body.is_active is True:
        action = "membership_reactivated"
    _audit(db, context.user.id, action, user_id,
           {"organization_id": context.organization.id, "stores": new_grants,
            "organization_role": body.organization_role, "is_active": body.is_active})
    db.commit()
    return ok({"updated": True, "sessions_revoked": True})
