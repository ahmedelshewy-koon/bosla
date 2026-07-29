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
from app.models.tenant import Store, StoreMembership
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
    rows = db.execute(
        select(
            Store,
            func.count(func.distinct(Order.id)).label("order_count"),
            func.count(func.distinct(Customer.id)).label("customer_count"),
            last_import.c.last_import_at,
            func.max(
                case(
                    (Import.created_at == last_import.c.last_import_at, Import.status),
                    else_=None,
                )
            ).label("last_import_status"),
        )
        .outerjoin(Order, Order.store_id == Store.id)
        .outerjoin(Customer, Customer.store_id == Store.id)
        .outerjoin(last_import, last_import.c.store_id == Store.id)
        .outerjoin(
            Import,
            (Import.store_id == Store.id)
            & (Import.created_at == last_import.c.last_import_at),
        )
        .where(*access_conditions)
        .group_by(Store.id, last_import.c.last_import_at)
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
        audit_tenant_change(
            db,
            actor_user_id=context.user.id,
            action="stores.create",
            entity_type="store",
            entity_id=store.id,
            changes=body.model_dump(),
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ValidationAppError(
            "معرّف المتجر مستخدم داخل هذه المنظمة.",
            "Store slug is already in use in this organization.",
        )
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
