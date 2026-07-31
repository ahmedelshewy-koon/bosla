from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    TenantContext,
    get_store_tenant_context,
    get_tenant_context,
    require_store_tenant_admin,
    require_tenant_admin,
)
from app.core.exceptions import NotFoundError, ValidationAppError
from app.database.session import get_db
from app.models.tenant import OrganizationMembership, Store, StoreMembership
from app.models.customer import Customer
from app.models.imports import Import
from app.models.order import Order
from app.schemas.common import ok
from app.schemas.tenants import StoreCreate, StoreResponse, StoreSummaryResponse, StoreUpdate
from app.services.tenant_service import audit_tenant_change

router = APIRouter()


def _store_data(store: Store) -> dict:
    return StoreResponse.model_validate(store).model_dump(mode="json")


def _store_not_found() -> None:
    raise NotFoundError(
        "المتجر المطلوب غير موجود.",
        "The requested store was not found.",
    )


@router.get("")
def list_stores(
    context: TenantContext = Depends(get_tenant_context),
    db: Session = Depends(get_db),
):
    access_conditions = [Store.organization_id == context.organization.id]
    if context.user.role != "admin" and (
        context.membership is None or context.membership.role != "admin"
    ):
        access_conditions.append(Store.id.in_(
            select(StoreMembership.store_id).where(
                StoreMembership.user_id == context.user.id,
                StoreMembership.is_active.is_(True),
            )
        ))
    last_import = (
        select(
            Import.store_id.label("store_id"),
            func.max(Import.created_at).label("last_import_at"),
        )
        .where(Import.deleted_at.is_(None))
        .group_by(Import.store_id)
        .subquery()
    )
    # order_count and customer_count are pre-aggregated per store in their own
    # subqueries — joining Order and Customer directly to Store in one query
    # would fan out to (orders × customers) intermediate rows per store before
    # COUNT(DISTINCT ...) could collapse them back down.
    order_counts = (
        select(
            Order.store_id.label("store_id"),
            func.count(func.distinct(Order.id)).label("order_count"),
        )
        .group_by(Order.store_id)
        .subquery()
    )
    customer_counts = (
        select(
            Customer.store_id.label("store_id"),
            func.count(func.distinct(Customer.id)).label("customer_count"),
        )
        .group_by(Customer.store_id)
        .subquery()
    )
    rows = db.execute(
        select(
            Store,
            func.coalesce(order_counts.c.order_count, 0).label("order_count"),
            func.coalesce(customer_counts.c.customer_count, 0).label("customer_count"),
            last_import.c.last_import_at,
            func.max(
                case(
                    (Import.created_at == last_import.c.last_import_at, Import.status),
                    else_=None,
                )
            ).label("last_import_status"),
        )
        .outerjoin(order_counts, order_counts.c.store_id == Store.id)
        .outerjoin(customer_counts, customer_counts.c.store_id == Store.id)
        .outerjoin(last_import, last_import.c.store_id == Store.id)
        .outerjoin(
            Import,
            (Import.store_id == Store.id)
            & (Import.created_at == last_import.c.last_import_at),
        )
        .where(*access_conditions)
        .group_by(
            Store.id, order_counts.c.order_count, customer_counts.c.customer_count,
            last_import.c.last_import_at,
        )
        .order_by(Store.name, Store.id)
    ).all()
    return ok([
        StoreSummaryResponse(
            **StoreResponse.model_validate(store).model_dump(),
            order_count=order_count,
            customer_count=customer_count,
            last_import_at=last_import_at,
            last_import_status=last_import_status,
        ).model_dump(mode="json")
        for store, order_count, customer_count, last_import_at, last_import_status in rows
    ])


@router.get("/{store_id}")
def get_store(
    context: TenantContext = Depends(get_store_tenant_context),
):
    return ok(_store_data(context.store))


@router.post("")
def create_store(
    body: StoreCreate,
    context: TenantContext = Depends(require_tenant_admin),
    db: Session = Depends(get_db),
):
    store = Store(
        organization_id=context.organization.id,
        name=body.name.strip(),
        slug=body.slug,
        domain=body.domain,
        company_name=body.company_name,
        image_url=body.image_url,
        api_url=body.api_url,
        platform=body.platform,
        country=body.country,
        timezone=body.timezone,
        currency=body.currency,
        is_active=True,
    )
    db.add(store)
    try:
        db.flush()
        db.add(StoreMembership(
            store_id=store.id,
            user_id=context.user.id,
            role="admin",
            is_active=True,
            granted_by_id=context.user.id,
        ))

        member_user_ids = list(dict.fromkeys(body.member_user_ids))
        if member_user_ids:
            organization_member_ids = {
                row[0] for row in db.execute(
                    select(OrganizationMembership.user_id).where(
                        OrganizationMembership.organization_id == context.organization.id,
                        OrganizationMembership.is_active.is_(True),
                    )
                ).all()
            }
            for user_id in member_user_ids:
                if user_id == context.user.id:
                    continue
                if user_id not in organization_member_ids:
                    raise ValidationAppError(
                        "بعض المستخدمين لا ينتمون لهذه المنظمة.",
                        "One or more users do not belong to this organization.",
                    )
                db.add(StoreMembership(
                    store_id=store.id,
                    user_id=user_id,
                    role="viewer",
                    is_active=True,
                    granted_by_id=context.user.id,
                ))

        audit_tenant_change(
            db,
            actor_user_id=context.user.id,
            action="stores.create",
            entity_type="store",
            entity_id=store.id,
            changes=body.model_dump(exclude={"member_user_ids"}),
            organization_id=context.organization.id,
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValidationAppError(
            "معرّف المتجر مستخدم داخل هذه المنظمة.",
            "Store slug is already in use in this organization.",
        )
    except ValidationAppError:
        db.rollback()
        raise
    db.refresh(store)
    return ok(_store_data(store))


@router.patch("/{store_id}")
def update_store(
    store_id: int,
    body: StoreUpdate,
    context: TenantContext = Depends(require_store_tenant_admin),
    db: Session = Depends(get_db),
):
    store = db.execute(
        select(Store).where(
            Store.id == store_id,
            Store.organization_id == context.organization.id,
        )
    ).scalar_one_or_none()
    if store is None:
        _store_not_found()
    changes: dict[str, object] = {}
    for field, value in body.model_dump(exclude_unset=True).items():
        if field == "name" and value is not None:
            value = str(value).strip()
        if getattr(store, field) != value:
            changes[field] = {"from": getattr(store, field), "to": value}
            setattr(store, field, value)
    if not changes:
        return ok(_store_data(store))
    if changes.get("is_active", {}).get("to") is False:
        other_active_count = db.scalar(
            select(func.count(Store.id)).where(
                Store.organization_id == context.organization.id,
                Store.id != store.id,
                Store.is_active.is_(True),
            )
        )
        if other_active_count == 0:
            raise ValidationAppError(
                "لا يمكن تعطيل آخر متجر نشط داخل المنظمة.",
                "The last active store in an organization cannot be deactivated.",
            )
    action = "stores.update"
    if "is_active" in changes:
        action = "stores.activate" if store.is_active else "stores.deactivate"
    audit_tenant_change(
        db,
        actor_user_id=context.user.id,
        action=action,
        entity_type="store",
        entity_id=store.id,
        changes=changes,
        organization_id=context.organization.id,
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValidationAppError(
            "معرّف المتجر مستخدم داخل هذه المنظمة.",
            "Store slug or domain is already in use in this organization.",
        )
    db.refresh(store)
    return ok(_store_data(store))
