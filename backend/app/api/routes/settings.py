from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_store_writer
from app.core.config import settings as app_settings
from app.core.constants import OrderStatus
from app.core.exceptions import NotFoundError
from app.database.session import get_db
from app.models.employee import Employee
from app.models.mapping_template import MappingTemplate
from app.models.status_mapping import StatusMapping
from app.models.user import User
from app.schemas.common import ok
from app.schemas.imports import EmployeeRequest, MappingTemplateRequest, StatusMappingRequest

router = APIRouter()


@router.get("")
def get_settings(user: User = Depends(get_current_user)):
    return ok({
        "currency": app_settings.DEFAULT_CURRENCY,
        "timezone": app_settings.DEFAULT_TIMEZONE,
        "locale": app_settings.DEFAULT_LOCALE,
        "max_upload_mb": app_settings.MAX_UPLOAD_SIZE_MB,
        "statuses": [s.value for s in OrderStatus],
    })


# --- Status mappings (section 15) ---
@router.get("/status-mappings")
def list_status_mappings(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.execute(select(StatusMapping).order_by(StatusMapping.original_value)).scalars().all()
    return ok([{"id": r.id, "original_value": r.original_value, "normalized_status": r.normalized_status} for r in rows])


@router.post("/status-mappings")
def upsert_status_mapping(body: StatusMappingRequest, db: Session = Depends(get_db),
                          user: User = Depends(require_store_writer)):
    existing = db.execute(
        select(StatusMapping).where(StatusMapping.original_value == body.original_value)
    ).scalar_one_or_none()
    if existing:
        existing.normalized_status = body.normalized_status
    else:
        existing = StatusMapping(original_value=body.original_value, normalized_status=body.normalized_status)
        db.add(existing)
    db.commit()
    return ok({"id": existing.id, "original_value": existing.original_value, "normalized_status": existing.normalized_status})


@router.delete("/status-mappings/{mapping_id}")
def delete_status_mapping(mapping_id: int, db: Session = Depends(get_db), user: User = Depends(require_store_writer)):
    row = db.get(StatusMapping, mapping_id)
    if not row:
        raise NotFoundError("لم يتم العثور على التعيين.", "Mapping not found.")
    db.delete(row)
    db.commit()
    return ok({"deleted": True})


# --- Mapping templates (section 10) ---
@router.get("/mapping-templates")
def list_templates(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.execute(select(MappingTemplate).order_by(MappingTemplate.name)).scalars().all()
    return ok([{"id": r.id, "name": r.name, "column_mapping": r.column_mapping} for r in rows])


@router.post("/mapping-templates")
def create_template(body: MappingTemplateRequest, db: Session = Depends(get_db),
                    user: User = Depends(require_store_writer)):
    existing = db.execute(select(MappingTemplate).where(MappingTemplate.name == body.name)).scalar_one_or_none()
    if existing:
        existing.column_mapping = body.column_mapping
    else:
        existing = MappingTemplate(name=body.name, column_mapping=body.column_mapping, created_by=user.id)
        db.add(existing)
    db.commit()
    return ok({"id": existing.id, "name": existing.name})


@router.delete("/mapping-templates/{template_id}")
def delete_template(template_id: int, db: Session = Depends(get_db), user: User = Depends(require_store_writer)):
    row = db.get(MappingTemplate, template_id)
    if not row:
        raise NotFoundError("لم يتم العثور على القالب.", "Template not found.")
    db.delete(row)
    db.commit()
    return ok({"deleted": True})


# --- Employees (label only — selectable on the shift-window report; see app.models.employee) ---
@router.get("/employees")
def list_employees(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    rows = db.execute(select(Employee).order_by(Employee.name)).scalars().all()
    return ok([{"id": r.id, "name": r.name} for r in rows])


@router.post("/employees")
def create_employee(body: EmployeeRequest, db: Session = Depends(get_db), user: User = Depends(require_store_writer)):
    existing = db.execute(select(Employee).where(Employee.name == body.name)).scalar_one_or_none()
    if not existing:
        existing = Employee(name=body.name)
        db.add(existing)
        db.commit()
    return ok({"id": existing.id, "name": existing.name})


@router.delete("/employees/{employee_id}")
def delete_employee(employee_id: int, db: Session = Depends(get_db), user: User = Depends(require_store_writer)):
    row = db.get(Employee, employee_id)
    if not row:
        raise NotFoundError("لم يتم العثور على الموظف.", "Employee not found.")
    db.delete(row)
    db.commit()
    return ok({"deleted": True})
