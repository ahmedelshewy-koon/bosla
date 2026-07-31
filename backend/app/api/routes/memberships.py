from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import TenantContext, require_tenant_admin
from app.core.constants import UserRole
from app.core.exceptions import NotFoundError, ValidationAppError
from app.database.session import get_db
from app.models.tenant import OrganizationMembership
from app.models.user import User
from app.schemas.common import ok
from app.schemas.tenants import (
    MembershipCreate,
    MembershipResponse,
    MembershipUpdate,
)
from app.services.tenant_service import audit_tenant_change

router = APIRouter()


def _membership_data(membership: OrganizationMembership, user: User) -> dict:
    return MembershipResponse(
        id=membership.id,
        organization_id=membership.organization_id,
        user_id=membership.user_id,
        user_name=user.name,
        user_email=user.email,
        role=membership.role,
        is_active=membership.is_active,
        created_at=membership.created_at,
        updated_at=membership.updated_at,
    ).model_dump(mode="json")


def _membership_not_found() -> None:
    raise NotFoundError(
        "العضوية المطلوبة غير موجودة.",
        "The requested membership was not found.",
    )


@router.get("")
def list_memberships(
    context: TenantContext = Depends(require_tenant_admin),
    db: Session = Depends(get_db),
):
    rows = db.execute(
        select(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(
            OrganizationMembership.organization_id == context.organization.id
        )
        .order_by(User.name, OrganizationMembership.id)
    ).all()
    return ok([_membership_data(membership, user) for membership, user in rows])


@router.post("")
def add_membership(
    body: MembershipCreate,
    context: TenantContext = Depends(require_tenant_admin),
    db: Session = Depends(get_db),
):
    user = db.get(User, body.user_id)
    if user is None:
        _membership_not_found()
    membership = OrganizationMembership(
        organization_id=context.organization.id,
        user_id=user.id,
        role=body.role,
        is_active=body.is_active,
    )
    db.add(membership)
    try:
        db.flush()
        audit_tenant_change(
            db,
            actor_user_id=context.user.id,
            action="memberships.create",
            entity_type="organization_membership",
            entity_id=membership.id,
            changes={
                "organization_id": membership.organization_id,
                "user_id": membership.user_id,
                "role": membership.role,
                "is_active": membership.is_active,
            },
            organization_id=context.organization.id,
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValidationAppError(
            "المستخدم عضو بالفعل في هذه المنظمة.",
            "The user already has a membership in this organization.",
        )
    db.refresh(membership)
    return ok(_membership_data(membership, user))


@router.patch("/{membership_id}")
def update_membership(
    membership_id: int,
    body: MembershipUpdate,
    context: TenantContext = Depends(require_tenant_admin),
    db: Session = Depends(get_db),
):
    row = db.execute(
        select(OrganizationMembership, User)
        .join(User, User.id == OrganizationMembership.user_id)
        .where(
            OrganizationMembership.id == membership_id,
            OrganizationMembership.organization_id == context.organization.id,
        )
    ).first()
    if row is None:
        _membership_not_found()
    membership, target_user = row
    values = body.model_dump(exclude_unset=True)
    if (
        target_user.id == context.user.id
        and values.get("role") == UserRole.ADMIN.value
        and membership.role != UserRole.ADMIN.value
    ):
        raise ValidationAppError(
            "لا يمكنك رفع صلاحيات عضويتك بنفسك.",
            "You cannot elevate your own membership role.",
        )

    removes_active_admin = (
        membership.role == UserRole.ADMIN.value
        and membership.is_active
        and (
            values.get("role", membership.role) != UserRole.ADMIN.value
            or values.get("is_active", membership.is_active) is False
        )
    )
    if removes_active_admin:
        active_admins = db.execute(
            select(func.count(OrganizationMembership.id)).where(
                OrganizationMembership.organization_id
                == context.organization.id,
                OrganizationMembership.role == UserRole.ADMIN.value,
                OrganizationMembership.is_active.is_(True),
            )
        ).scalar_one()
        if active_admins <= 1:
            raise ValidationAppError(
                "لا يمكن تعطيل أو خفض صلاحية آخر مدير نشط.",
                "The last active tenant administrator cannot be disabled or demoted.",
            )

    changes: dict[str, object] = {}
    for field, value in values.items():
        if getattr(membership, field) != value:
            changes[field] = {
                "from": getattr(membership, field),
                "to": value,
            }
            setattr(membership, field, value)
    if not changes:
        return ok(_membership_data(membership, target_user))
    action = "memberships.update"
    if "is_active" in changes:
        action = (
            "memberships.activate"
            if membership.is_active
            else "memberships.deactivate"
        )
    audit_tenant_change(
        db,
        actor_user_id=context.user.id,
        action=action,
        entity_type="organization_membership",
        entity_id=membership.id,
        changes=changes,
        organization_id=context.organization.id,
    )
    db.commit()
    db.refresh(membership)
    return ok(_membership_data(membership, target_user))
