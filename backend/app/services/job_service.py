"""Background job lifecycle (Track E): create, run, cancel, retry, cleanup.

State machine: queued → running → completed | failed | cancelled.
The ``jobs`` DB row is authoritative; the queue only carries job ids. Workers
open their own DB sessions (``SessionLocal``) so this module is process-agnostic:
the same ``run_job`` executes under RQ, a dev thread, or a test.
"""

from __future__ import annotations

import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import metrics
from app.core.config import settings
from app.core.exceptions import AppError, NotFoundError, ValidationAppError
from app.core.store_scope import reset_store_id, set_store_id
from app.models.job import Job
from app.schemas.lifecycle import LifecycleFilter

logger = logging.getLogger("bosla.jobs")

JOB_TYPES = {"import_confirm", "import_reprocess", "export"}
ACTIVE_STATUSES = ("queued", "running")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _export_dir() -> Path:
    d = Path(settings.EXPORT_DIR)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _output_path(job: Job) -> Path:
    # Server-generated name only — never derived from client input.
    return _export_dir() / f"{job.public_id}.bin"


# --------------------------------------------------------------------------- #
# Creation (idempotent) and queries
# --------------------------------------------------------------------------- #
def create_job(
    db: Session,
    *,
    type_: str,
    user_id: int,
    import_id: int | None = None,
    params: dict | None = None,
) -> tuple[Job, bool]:
    """Create a job or return the existing active duplicate. -> (job, created)"""
    if type_ not in JOB_TYPES:
        raise ValidationAppError("نوع المهمة غير صالح.", "Invalid job type.")

    # Idempotency: one active job per (type, import, user, params-kind).
    stmt = select(Job).where(
        Job.type == type_,
        Job.user_id == user_id,
        Job.status.in_(ACTIVE_STATUSES),
    )
    if import_id is not None:
        stmt = stmt.where(Job.import_id == import_id)
    if type_ == "export" and params and params.get("kind"):
        existing_all = db.execute(stmt).scalars().all()
        existing = next(
            (j for j in existing_all
             if (j.params_json or {}).get("kind") == params["kind"]
             and (j.params_json or {}).get("filters") == params.get("filters")),
            None,
        )
    else:
        existing = db.execute(stmt.order_by(Job.id.desc())).scalars().first()
    if existing is not None:
        return existing, False

    job = Job(
        public_id=str(uuid.uuid4()),
        type=type_,
        user_id=user_id,
        import_id=import_id,
        params_json=params or {},
        status="queued",
        progress=0,
        expires_at=_now() + timedelta(days=settings.JOB_RETENTION_DAYS),
    )
    db.add(job)
    db.commit()
    return job, True


def get_job(db: Session, public_id: str, *, user_id: int, is_admin: bool) -> Job:
    job = db.execute(select(Job).where(Job.public_id == public_id)).scalar_one_or_none()
    if job is None or (not is_admin and job.user_id != user_id):
        # Same 404 for "missing" and "not yours": don't leak other users' jobs.
        raise NotFoundError("المهمة غير موجودة.", "Job not found.")
    return job


def job_row(job: Job) -> dict:
    return {
        "id": job.public_id,
        "type": job.type,
        "kind": (job.params_json or {}).get("kind"),
        "import_id": job.import_id,
        "status": job.status,
        "progress": job.progress,
        "progress_stage": job.progress_stage,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "started_at": job.started_at.isoformat() if job.started_at else None,
        "finished_at": job.finished_at.isoformat() if job.finished_at else None,
        "error": None if not job.error_code else {
            "code": job.error_code,
            "message_ar": job.error_ar,
            "message_en": job.error_en,
        },
        "output": None if not job.output_filename else {
            "filename": job.output_filename,
            "media_type": job.output_media_type,
            "size": job.output_size,
        },
        "attempts": job.attempts,
    }


def cancel_job(db: Session, job: Job) -> Job:
    if job.status != "queued":
        raise ValidationAppError(
            "لا يمكن إلغاء المهمة إلا وهي في قائمة الانتظار.",
            "Only queued jobs can be cancelled.",
        )
    job.status = "cancelled"
    job.finished_at = _now()
    db.commit()
    return job


def retry_job(db: Session, job: Job) -> tuple[Job, bool]:
    if job.status != "failed":
        raise ValidationAppError(
            "يمكن إعادة المحاولة للمهام الفاشلة فقط.", "Only failed jobs can be retried."
        )
    return create_job(
        db, type_=job.type, user_id=job.user_id,
        import_id=job.import_id, params=job.params_json,
    )


# --------------------------------------------------------------------------- #
# Execution (worker entrypoint)
# --------------------------------------------------------------------------- #
def run_job(public_id: str) -> None:
    """Execute one job to completion. Runs in the worker process."""
    from app.database.session import SessionLocal

    db = SessionLocal()
    scope_token = None
    try:
        job = db.execute(select(Job).where(Job.public_id == public_id)).scalar_one_or_none()
        if job is None:
            logger.warning("job %s vanished before execution", public_id)
            return
        scope_token = set_store_id(job.store_id)
        if job.status == "cancelled":
            return
        if job.status == "running":
            logger.warning("job %s already running — skipping duplicate delivery", public_id)
            return

        job.status = "running"
        job.started_at = _now()
        job.attempts += 1
        db.commit()
        job_type = job.type
        t0 = time.perf_counter()
        logger.info("job start id=%s type=%s", job.public_id, job_type)

        try:
            _dispatch(db, job)
        except AppError as exc:
            _mark_failed(db, job, exc.code, exc.message_ar, exc.message_en)
            metrics.record_job(job_type, "failed", time.perf_counter() - t0)
            return
        except Exception:
            logger.exception("job %s crashed", public_id)
            _mark_failed(
                db, job, "JOB_FAILED",
                "فشل تنفيذ المهمة. حاول مجددًا أو تواصل مع المسؤول.",
                "The job failed. Retry or contact an administrator.",
            )
            metrics.record_job(job_type, "failed", time.perf_counter() - t0)
            return

        job.status = "completed"
        job.progress = 100
        job.finished_at = _now()
        db.commit()
        duration = time.perf_counter() - t0
        metrics.record_job(job_type, "completed", duration)
        logger.info("job done id=%s type=%s duration=%.1fs", job.public_id, job_type, duration)
    finally:
        if scope_token is not None:
            reset_store_id(scope_token)
        db.close()


def _mark_failed(db: Session, job: Job, code: str, ar: str, en: str) -> None:
    db.rollback()
    job = db.merge(job)
    job.status = "failed"
    job.finished_at = _now()
    job.error_code = code
    job.error_ar = ar
    job.error_en = en
    # Failed jobs must not leave partial artifacts behind.
    _output_path(job).unlink(missing_ok=True)
    job.output_filename = None
    job.output_media_type = None
    job.output_size = None
    db.commit()
    logger.info("job failed id=%s code=%s", job.public_id, code)


def _dispatch(db: Session, job: Job) -> None:
    from app.services import export_builders, import_service

    params = job.params_json or {}
    if job.type == "import_confirm":
        job.progress, job.progress_stage = 10, "معالجة البيانات"
        db.commit()
        import_service.confirm_import(
            db, job.import_id, params.get("duplicate_action"), job.user_id
        )
    elif job.type == "import_reprocess":
        job.progress, job.progress_stage = 10, "إعادة المعالجة"
        db.commit()
        import_service.reprocess(db, job.import_id, job.user_id)
    elif job.type == "export":
        job.progress, job.progress_stage = 10, "توليد التقرير"
        db.commit()
        f = LifecycleFilter(**(params.get("filters") or {}))
        content, filename, media_type = export_builders.build_export(
            params["kind"], db, f, customer_key=params.get("customer_key")
        )
        job.progress, job.progress_stage = 80, "حفظ الملف"
        db.commit()
        path = _output_path(job)
        path.write_bytes(content)
        job.output_filename = filename
        job.output_media_type = media_type
        job.output_size = len(content)
        job.expires_at = _now() + timedelta(hours=settings.EXPORT_RETENTION_HOURS)
        db.commit()
    else:  # pragma: no cover — create_job validates types
        raise ValidationAppError("نوع المهمة غير صالح.", "Invalid job type.")


def output_file(job: Job) -> Path:
    """Path of a completed job's artifact (server-controlled name only)."""
    path = _output_path(job)
    if job.status != "completed" or not job.output_filename or not path.exists():
        raise NotFoundError("الملف غير متاح.", "Output file is not available.")
    return path


# --------------------------------------------------------------------------- #
# Recovery & cleanup
# --------------------------------------------------------------------------- #
def reconcile_orphans(db: Session, *, requeue) -> int:
    """On worker startup: re-dispatch queued jobs, fail stale running ones.

    A ``running`` row whose worker died stays running forever otherwise. We
    mark it failed (retryable) and reset a PROCESSING import back to VALIDATED
    so the user can retry safely (persistence is transactional, so a killed
    worker never leaves partial orders).
    """
    from app.core.constants import ImportStatus
    from app.models.imports import Import

    recovered = 0
    stale_running = db.execute(select(Job).where(Job.status == "running")).scalars().all()
    metrics.record_worker_failures(len(stale_running))
    for job in stale_running:
        job.status = "failed"
        job.error_code = "WORKER_RESTART"
        job.error_ar = "توقفت المعالجة بسبب إعادة تشغيل الخادم. أعد المحاولة."
        job.error_en = "Processing was interrupted by a restart. Please retry."
        job.finished_at = _now()
        _output_path(job).unlink(missing_ok=True)
        if job.import_id is not None:
            imp = db.get(Import, job.import_id)
            if imp is not None and imp.status == ImportStatus.PROCESSING.value:
                imp.status = ImportStatus.VALIDATED.value
                imp.progress = 0
        recovered += 1
    db.commit()

    queued = db.execute(select(Job).where(Job.status == "queued")).scalars().all()
    for job in queued:
        requeue(job.public_id)
        recovered += 1
    metrics.record_orphans_recovered(recovered)
    return recovered


def cleanup_expired(db: Session) -> int:
    """Remove expired jobs and their artifacts (scheduled/opportunistic)."""
    now = _now()
    expired = db.execute(
        select(Job).where(Job.expires_at.is_not(None), Job.expires_at < now)
    ).scalars().all()
    for job in expired:
        _output_path(job).unlink(missing_ok=True)
        db.delete(job)
    db.commit()
    return len(expired)
