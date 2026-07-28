"""Background job system (Track E): state machine, idempotency, recovery,
ownership, cleanup, and RQ/fakeredis integration."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

import app.database.session as db_session
import app.models  # noqa: F401
from app.core.config import settings
from app.core.constants import ImportStatus
from app.core.exceptions import NotFoundError, ValidationAppError
from app.database.session import Base
from app.models.imports import Import
from app.models.job import Job
from app.models.order import Order
from app.models.user import User
from app.services import job_service


@pytest.fixture()
def factory(tmp_path, monkeypatch):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'jobs.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, expire_on_commit=False)
    # run_job opens its own session via SessionLocal — point it at this DB.
    monkeypatch.setattr(db_session, "SessionLocal", TestSession)
    monkeypatch.setattr(settings, "EXPORT_DIR", str(tmp_path / "exports"))
    yield TestSession
    engine.dispose()


@pytest.fixture()
def db(factory):
    with factory() as session:
        yield session


def _seed(db) -> tuple[int, int]:
    user = User(name="U", email="u@example.com", password_hash="x", role="analyst")
    db.add(user)
    imp = Import(original_filename="t.xlsx", stored_filename="x", file_hash="H",
                 file_size=1, file_type="xlsx", status="COMPLETED")
    db.add(imp)
    db.flush()
    db.add(Order(import_id=imp.id, order_number="O1", customer_key="C1",
                 created_at_parsed=datetime(2026, 6, 5), has_valid_time=True,
                 order_status_normalized="COMPLETED", order_total=100.0,
                 total_source="original"))
    db.commit()
    return user.id, imp.id


def test_create_job_is_idempotent(db):
    user_id, imp_id = _seed(db)
    j1, created1 = job_service.create_job(db, type_="import_confirm",
                                          user_id=user_id, import_id=imp_id)
    j2, created2 = job_service.create_job(db, type_="import_confirm",
                                          user_id=user_id, import_id=imp_id)
    assert created1 is True and created2 is False
    assert j1.public_id == j2.public_id


def test_export_job_completes_and_writes_artifact(db):
    user_id, _ = _seed(db)
    job, _ = job_service.create_job(
        db, type_="export", user_id=user_id,
        params={"kind": "vendors_excel", "filters": {}},
    )
    job_service.run_job(job.public_id)

    db.expire_all()
    fresh = db.execute(select(Job).where(Job.public_id == job.public_id)).scalar_one()
    assert fresh.status == "completed"
    assert fresh.progress == 100
    assert fresh.output_filename and fresh.output_filename.endswith(".xlsx")
    path = job_service.output_file(fresh)
    assert path.exists()
    assert path.read_bytes()[:2] == b"PK"
    assert fresh.expires_at is not None


def test_failed_job_exposes_safe_error_and_cleans_artifacts(db):
    user_id, _ = _seed(db)
    job, _ = job_service.create_job(
        db, type_="export", user_id=user_id,
        params={"kind": "no_such_export", "filters": {}},
    )
    # An unknown export kind raises KeyError inside the builder → failed job,
    # surfaced as a safe generic error (no traceback, no internal detail).
    job_service.run_job(job.public_id)

    db.expire_all()
    fresh = db.execute(select(Job).where(Job.public_id == job.public_id)).scalar_one()
    assert fresh.status == "failed"
    assert fresh.error_code
    assert fresh.error_ar and fresh.error_en
    # No stack traces or paths leak into the stored error.
    assert "Traceback" not in (fresh.error_en or "")
    assert fresh.output_filename is None
    with pytest.raises(NotFoundError):
        job_service.output_file(fresh)


def test_ownership_enforced_unless_admin(db):
    user_id, imp_id = _seed(db)
    other = User(name="O", email="o@example.com", password_hash="x", role="viewer")
    db.add(other)
    db.commit()
    job, _ = job_service.create_job(db, type_="import_confirm",
                                    user_id=user_id, import_id=imp_id)

    with pytest.raises(NotFoundError):
        job_service.get_job(db, job.public_id, user_id=other.id, is_admin=False)
    assert job_service.get_job(db, job.public_id, user_id=other.id, is_admin=True)
    assert job_service.get_job(db, job.public_id, user_id=user_id, is_admin=False)


def test_cancel_only_queued_and_retry_only_failed(db):
    user_id, imp_id = _seed(db)
    job, _ = job_service.create_job(db, type_="import_confirm",
                                    user_id=user_id, import_id=imp_id)
    cancelled = job_service.cancel_job(db, job)
    assert cancelled.status == "cancelled"
    with pytest.raises(ValidationAppError):
        job_service.cancel_job(db, cancelled)
    with pytest.raises(ValidationAppError):
        job_service.retry_job(db, cancelled)

    job.status = "failed"
    db.commit()
    new_job, created = job_service.retry_job(db, job)
    assert created and new_job.public_id != job.public_id
    assert new_job.status == "queued"


def test_restart_recovery_requeues_and_unlocks_imports(db):
    """Simulated API/worker restart: running jobs fail safely, queued survive."""
    user_id, imp_id = _seed(db)
    running, _ = job_service.create_job(db, type_="import_confirm",
                                        user_id=user_id, import_id=imp_id)
    running.status = "running"
    imp = db.get(Import, imp_id)
    imp.status = ImportStatus.PROCESSING.value
    queued, _ = job_service.create_job(db, type_="export", user_id=user_id,
                                       params={"kind": "vendors_excel", "filters": {}})
    db.commit()

    requeued: list[str] = []
    recovered = job_service.reconcile_orphans(db, requeue=requeued.append)

    db.expire_all()
    assert recovered == 2
    assert requeued == [queued.public_id]
    dead = db.execute(select(Job).where(Job.public_id == running.public_id)).scalar_one()
    assert dead.status == "failed"
    assert dead.error_code == "WORKER_RESTART"
    # The import is unlocked so the user can confirm again.
    assert db.get(Import, imp_id).status == ImportStatus.VALIDATED.value


def test_cleanup_expired_removes_rows_and_files(db, tmp_path):
    user_id, _ = _seed(db)
    job, _ = job_service.create_job(db, type_="export", user_id=user_id,
                                    params={"kind": "vendors_excel", "filters": {}})
    job_service.run_job(job.public_id)
    db.expire_all()
    fresh = db.execute(select(Job).where(Job.public_id == job.public_id)).scalar_one()
    artifact = job_service.output_file(fresh)
    assert artifact.exists()

    fresh.expires_at = datetime.now(timezone.utc) - timedelta(hours=1)
    db.commit()
    removed = job_service.cleanup_expired(db)
    assert removed == 1
    assert not artifact.exists()
    assert db.execute(select(Job)).scalars().all() == []


def test_rq_roundtrip_with_fakeredis(db, monkeypatch):
    """The queue transports job ids and the enqueued callable executes them.

    RQ's SimpleWorker uses a SIGALRM death penalty that doesn't exist on
    Windows, so we drive the queue directly: enqueue, then dequeue and invoke
    the stored callable exactly as a worker process would.
    """
    import fakeredis
    from rq import Queue

    user_id, _ = _seed(db)
    job, _ = job_service.create_job(db, type_="export", user_id=user_id,
                                    params={"kind": "vendors_excel", "filters": {}})

    connection = fakeredis.FakeStrictRedis()
    queue = Queue(settings.JOB_QUEUE_NAME, connection=connection)
    enqueued = queue.enqueue(job_service.run_job, job.public_id)

    # A worker would pop this and call func(*args); do exactly that.
    rq_job = queue.fetch_job(enqueued.id)
    assert rq_job.func == job_service.run_job
    rq_job.func(*rq_job.args)

    db.expire_all()
    fresh = db.execute(select(Job).where(Job.public_id == job.public_id)).scalar_one()
    assert fresh.status == "completed"
