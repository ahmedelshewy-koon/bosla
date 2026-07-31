from __future__ import annotations

from fastapi import APIRouter, Depends, Query, UploadFile
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_store_writer
from app.core.rate_limit import user_rate_limit
from app.database.session import get_db
from app.models.imports import Import
from app.models.user import User
from app.schemas.common import ok
from app.schemas.imports import ConfirmRequest, MappingRequest, PreviewRequest
from app.services import import_service

router = APIRouter()


@router.post("/upload", dependencies=[
    Depends(user_rate_limit("upload", "UPLOAD_RATE_LIMIT_PER_MINUTE")),
])
def upload(file: UploadFile, db: Session = Depends(get_db), user: User = Depends(require_store_writer)):
    imp, duplicate = import_service.save_upload(db, file, user.id)
    return ok({
        "import_id": imp.id,
        "filename": imp.original_filename,
        "file_size": imp.file_size,
        "file_type": imp.file_type,
        "file_hash": imp.file_hash,
        "sheets": import_service.list_sheets(db, imp.id),
        "duplicate": None if not duplicate else {
            "import_id": duplicate.id,
            "filename": duplicate.original_filename,
            "imported_at": duplicate.created_at.isoformat(),
            "order_count": duplicate.order_count,
        },
    })


@router.post("/{import_id}/preview")
def preview(import_id: int, body: PreviewRequest, db: Session = Depends(get_db),
            user: User = Depends(require_store_writer)):
    return ok(import_service.preview(db, import_id, body.sheet_name, body.header_row, body.limit))


@router.post("/{import_id}/map-columns")
def map_columns(import_id: int, body: MappingRequest, db: Session = Depends(get_db),
                user: User = Depends(require_store_writer)):
    return ok(import_service.set_mapping(
        db, import_id, body.mapping, body.sheet_name, body.header_row, body.settings
    ))


@router.post("/{import_id}/validate")
def validate(import_id: int, db: Session = Depends(get_db), user: User = Depends(require_store_writer)):
    return ok(import_service.validate_import(db, import_id))


@router.post("/{import_id}/confirm", dependencies=[
    Depends(user_rate_limit("confirm", "RATE_LIMIT_CONFIRM_PER_MINUTE")),
])
def confirm(import_id: int, body: ConfirmRequest, db: Session = Depends(get_db),
            user: User = Depends(require_store_writer)):
    return ok(import_service.confirm_import(db, import_id, body.duplicate_action, user.id))


@router.post("/{import_id}/reprocess", dependencies=[
    Depends(user_rate_limit("reprocess", "RATE_LIMIT_CONFIRM_PER_MINUTE")),
])
def reprocess(import_id: int, db: Session = Depends(get_db), user: User = Depends(require_store_writer)):
    return ok(import_service.reprocess(db, import_id, user.id))


@router.get("")
def list_imports(page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100),
                 db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    base = select(Import).where(Import.deleted_at.is_(None)).order_by(desc(Import.created_at))
    total = db.execute(select(Import).where(Import.deleted_at.is_(None))).scalars().all()
    rows = db.execute(base.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    return ok({
        "items": [_import_row(i) for i in rows],
        "total": len(total),
        "page": page,
        "page_size": page_size,
        "pages": (len(total) + page_size - 1) // page_size,
    })


@router.get("/{import_id}")
def get_import(import_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    imp = import_service.get_import(db, import_id)
    return ok({**_import_row(imp), "mapping": imp.mapping_json, "settings": imp.settings_json,
               "progress": imp.progress, "progress_stage": imp.progress_stage})


@router.delete("/{import_id}")
def delete_import(import_id: int, db: Session = Depends(get_db), user: User = Depends(require_store_writer)):
    import_service.soft_delete(db, import_id, user.id)
    return ok({"deleted": True})


def _import_row(i: Import) -> dict:
    return {
        "id": i.id,
        "original_filename": i.original_filename,
        "file_size": i.file_size,
        "file_hash": i.file_hash,
        "file_type": i.file_type,
        "sheet_name": i.sheet_name,
        "row_count": i.row_count,
        "valid_row_count": i.valid_row_count,
        "issue_count": i.issue_count,
        "order_count": i.order_count,
        "total_sales": float(i.total_sales or 0),
        "date_from": i.date_from.isoformat() if i.date_from else None,
        "date_to": i.date_to.isoformat() if i.date_to else None,
        "status": i.status,
        "duplicate_action": i.duplicate_action,
        "created_at": i.created_at.isoformat(),
    }
