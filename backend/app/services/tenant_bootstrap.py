from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.constants import UserRole
from app.models.tenant import Organization, OrganizationMembership, Store
from app.models.user import User


def bootstrap_default_tenant(
    db: Session,
    *,
    admin_email: str | None = None,
    organization_name: str = "Bosla",
    organization_slug: str = "default",
    store_name: str = "Default Store",
    store_slug: str = "default",
) -> tuple[Organization, Store, OrganizationMembership]:
    """Create the initial tenant for the existing Admin, idempotently.

    Once created, the oldest Admin membership and oldest store are treated as
    the defaults. This keeps reruns idempotent even after either entity is
    renamed, and it never creates another User.
    """
    email = (admin_email or settings.FIRST_ADMIN_EMAIL).strip().lower()
    admin = db.execute(
        select(User).where(User.email == email, User.is_active.is_(True))
    ).scalar_one_or_none()
    if admin is None or admin.role != UserRole.ADMIN.value:
        raise RuntimeError("the configured active Admin must already exist")

    membership = db.execute(
        select(OrganizationMembership)
        .where(OrganizationMembership.user_id == admin.id)
        .order_by(OrganizationMembership.created_at, OrganizationMembership.id)
    ).scalars().first()
    if membership is None:
        organization = db.execute(
            select(Organization).where(Organization.slug == organization_slug)
        ).scalar_one_or_none()
        if organization is None:
            organization = Organization(
                name=organization_name, slug=organization_slug, is_active=True
            )
            db.add(organization)
            db.flush()
        membership = OrganizationMembership(
            organization_id=organization.id,
            user_id=admin.id,
            role=UserRole.ADMIN.value,
            is_active=True,
        )
        db.add(membership)
        db.flush()
    else:
        organization = db.get(Organization, membership.organization_id)
        if organization is None:
            raise RuntimeError("default membership references a missing organization")

    store = db.execute(
        select(Store)
        .where(Store.organization_id == organization.id)
        .order_by(Store.created_at, Store.id)
    ).scalars().first()
    if store is None:
        store = Store(
            organization_id=organization.id,
            name=store_name,
            slug=store_slug,
            timezone=settings.DEFAULT_TIMEZONE,
            currency=settings.DEFAULT_CURRENCY.upper(),
            is_active=True,
        )
        db.add(store)
        db.flush()

    db.commit()
    db.refresh(organization)
    db.refresh(store)
    db.refresh(membership)
    return organization, store, membership
