from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    TenantContext,
    get_current_user,
    get_tenant_context,
    require_admin,
    require_tenant_management_admin,
)
from app.core.constants import UserRole
from app.core.exceptions import ValidationAppError
from app.database.session import get_db
from app.models.tenant import Organization, OrganizationMembership
from app.models.user import User
from app.schemas.common import ok
from app.schemas.tenants import (
    OrganizationAccessResponse,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationUpdate,
)
from app.services.tenant_service import audit_tenant_change

router = APIRouter()


def _organization_data(
    organization: Organization, role: str | None = None
) -> dict:
    base = OrganizationResponse.model_validate(organization).model_dump(mode="json")
    if role is None:
        return base
    return OrganizationAccessResponse(
        **base, membership_role=role
    ).model_dump(mode="json")


@router.get("")
def list_organizations(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if user.role == UserRole.ADMIN.value:
        organizations = db.execute(
            select(Organization).order_by(Organization.name, Organization.id)
        ).scalars().all()
        return ok([_organization_data(org, "global_admin") for org in organizations])
    rows = db.execute(
        select(Organization, OrganizationMembership.role)
        .join(
            OrganizationMembership,
            OrganizationMembership.organization_id == Organization.id,
        )
        .where(
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active.is_(True),
        )
        .order_by(Organization.name, Organization.id)
    ).all()
    return ok([_organization_data(org, role) for org, role in rows])


@router.get("/{organization_id}")
def get_organization(
    context: TenantContext = Depends(get_tenant_context),
):
    return ok(
        _organization_data(
            context.organization,
            "global_admin" if context.membership is None else context.membership.role,
        )
    )


@router.post("")
def create_organization(
    body: OrganizationCreate,
    user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    organization = Organization(name=body.name.strip(), slug=body.slug, is_active=True)
    db.add(organization)
    try:
        db.flush()
        membership = OrganizationMembership(
            organization_id=organization.id,
            user_id=user.id,
            role=UserRole.ADMIN.value,
            is_active=True,
        )
        db.add(membership)
        db.flush()
        audit_tenant_change(
            db,
            actor_user_id=user.id,
            action="organizations.create",
            entity_type="organization",
            entity_id=organization.id,
            changes={"name": organization.name, "slug": organization.slug},
            organization_id=organization.id,
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValidationAppError(
            "معرّف المنظمة مستخدم بالفعل.",
            "Organization slug is already in use.",
        )
    db.refresh(organization)
    return ok(_organization_data(organization, UserRole.ADMIN.value))


@router.patch("/{organization_id}")
def update_organization(
    body: OrganizationUpdate,
    context: TenantContext = Depends(require_tenant_management_admin),
    db: Session = Depends(get_db),
):
    organization = context.organization
    changes: dict[str, object] = {}
    for field, value in body.model_dump(exclude_unset=True).items():
        if field == "name" and value is not None:
            value = str(value).strip()
        if getattr(organization, field) != value:
            changes[field] = {"from": getattr(organization, field), "to": value}
            setattr(organization, field, value)
    if not changes:
        return ok(_organization_data(
            organization,
            "global_admin" if context.membership is None else context.membership.role,
        ))
    action = "organizations.update"
    if "is_active" in changes:
        action = (
            "organizations.activate"
            if organization.is_active
            else "organizations.deactivate"
        )
    audit_tenant_change(
        db,
        actor_user_id=context.user.id,
        action=action,
        entity_type="organization",
        entity_id=organization.id,
        changes=changes,
        organization_id=organization.id,
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValidationAppError(
            "معرّف المنظمة مستخدم بالفعل.",
            "Organization slug is already in use.",
        )
    db.refresh(organization)
    return ok(_organization_data(
        organization,
        "global_admin" if context.membership is None else context.membership.role,
    ))
