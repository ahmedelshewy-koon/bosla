"""Background job APIs (Track E): create, poll, cancel, retry, download."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_analyst, require_viewer
from app.core import queue
from app.core.constants import UserRole
from app.core.rate_limit import user_rate_limit
from app.database.session import get_db
from app.models.job import Job
from app.models.user import User
from app.schemas.common import ok
from app.schemas.lifecycle import LifecycleFilter, lifecycle_filter_params
from app.services import job_service
from app.services.export_builders import BUILDERS
from app.core.exceptions import ValidationAppError

router = APIRouter()


def _is_admin(user: User) -> bool:
    return user.role == UserRole.ADMIN.value


# ------------------------------------------------------------------ creation
@router.post("/imports/{import_id}/confirm", dependencies=[
    Depends(user_rate_limit("confirm", "RATE_LIMIT_CONFIRM_PER_MINUTE")),
])
def confirm_import_job(import_id: int, duplicate_action: str | None = Query(None),
                       db: Session = Depends(get_db), user: User = Depends(require_analyst)):
    job, created = job_service.create_job(
        db, type_="import_confirm", user_id=user.id, import_id=import_id,
        params={"duplicate_action": duplicate_action},
    )
    if created:
        queue.enqueue(job.public_id)
    return ok({**job_service.job_row(job), "deduplicated": not created})


@router.post("/imports/{import_id}/reprocess", dependencies=[
    Depends(user_rate_limit("reprocess", "RATE_LIMIT_CONFIRM_PER_MINUTE")),
])
def reprocess_import_job(import_id: int, db: Session = Depends(get_db),
                         user: User = Depends(get_current_user)):
    if not _is_admin(user):
        from app.core.exceptions import ForbiddenError

        raise ForbiddenError("لا تملك صلاحية تنفيذ هذا الإجراء.", "Insufficient permissions.")
    job, created = job_service.create_job(
        db, type_="import_reprocess", user_id=user.id, import_id=import_id,
    )
    if created:
        queue.enqueue(job.public_id)
    return ok({**job_service.job_row(job), "deduplicated": not created})


@router.post("/exports/{kind}", dependencies=[
    Depends(user_rate_limit("export", "RATE_LIMIT_EXPORT_PER_MINUTE")),
])
def export_job(kind: str, customer_key: str | None = Query(None),
               f: LifecycleFilter = Depends(lifecycle_filter_params),
               db: Session = Depends(get_db), user: User = Depends(require_viewer)):
    if kind not in BUILDERS:
        raise ValidationAppError("نوع التصدير غير معروف.", "Unknown export kind.")
    job, created = job_service.create_job(
        db, type_="export", user_id=user.id,
        params={
            "kind": kind,
            "customer_key": customer_key,
            "filters": f.model_dump(exclude_none=True, mode="json"),
        },
    )
    if created:
        queue.enqueue(job.public_id)
    return ok({**job_service.job_row(job), "deduplicated": not created})


# ------------------------------------------------------------------ queries
@router.get("")
def list_jobs(import_id: int | None = Query(None), status: str | None = Query(None),
              limit: int = Query(20, ge=1, le=100),
              db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    stmt = select(Job).order_by(Job.id.desc()).limit(limit)
    if not _is_admin(user):
        stmt = stmt.where(Job.user_id == user.id)
    if import_id is not None:
        stmt = stmt.where(Job.import_id == import_id)
    if status:
        stmt = stmt.where(Job.status == status)
    rows = db.execute(stmt).scalars().all()
    return ok([job_service.job_row(j) for j in rows])


@router.get("/{public_id}")
def get_job(public_id: str, db: Session = Depends(get_db),
            user: User = Depends(get_current_user)):
    job = job_service.get_job(db, public_id, user_id=user.id, is_admin=_is_admin(user))
    return ok(job_service.job_row(job))


@router.post("/{public_id}/cancel")
def cancel_job(public_id: str, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    job = job_service.get_job(db, public_id, user_id=user.id, is_admin=_is_admin(user))
    return ok(job_service.job_row(job_service.cancel_job(db, job)))


@router.post("/{public_id}/retry")
def retry_job(public_id: str, db: Session = Depends(get_db),
              user: User = Depends(get_current_user)):
    job = job_service.get_job(db, public_id, user_id=user.id, is_admin=_is_admin(user))
    new_job, created = job_service.retry_job(db, job)
    if created:
        queue.enqueue(new_job.public_id)
    return ok(job_service.job_row(new_job))


@router.get("/{public_id}/download")
def download_job(public_id: str, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    job = job_service.get_job(db, public_id, user_id=user.id, is_admin=_is_admin(user))
    path = job_service.output_file(job)
    filename = job.output_filename or "export.bin"
    # RFC 5987 filename* handles the Arabic report names safely.
    disposition = f"attachment; filename*=UTF-8''{quote(filename)}"
    return Response(
        content=path.read_bytes(),
        media_type=job.output_media_type or "application/octet-stream",
        headers={"Content-Disposition": disposition},
    )
