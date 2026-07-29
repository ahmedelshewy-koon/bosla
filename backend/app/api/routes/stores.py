from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import (
    TenantContext,
    get_store_tenant_context,
    get_tenant_context,
    require_tenant_admin,
)
from app.core.exceptions import NotFoundError, ValidationAppError
from app.database.session import get_db
from app.models.tenant import Store
from app.schemas.common import ok
from app.schemas.tenants import StoreCreate, StoreResponse, StoreUpdate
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
    stores = db.execute(
        select(Store)
        .where(Store.organization_id == context.organization.id)
        .order_by(Store.name, Store.id)
    ).scalars().all()
    return ok([_store_data(store) for store in stores])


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
        timezone=body.timezone,
        currency=body.currency,
        is_active=True,
    )
    db.add(store)
    try:
        db.flush()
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
    context: TenantContext = Depends(require_tenant_admin),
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
            "Store slug is already in use in this organization.",
        )
    db.refresh(store)
    return ok(_store_data(store))
