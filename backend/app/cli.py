"""Management CLI: ``python -m app.cli <command>``.

Setup commands (unchanged, used by docker-compose / render startup):
    seed        create the bootstrap admin + seed status mappings (idempotent)
    demo        generate a demo Excel file and import it end-to-end
    createdb    create all tables directly (dev shortcut, bypasses alembic)

Operational commands (Track I) — safe to rerun, structured JSON logs on stderr,
non-zero exit on failure, never print secrets:
    cleanup-sessions   delete refresh sessions expired/revoked past retention
    cleanup-jobs       delete expired jobs and their export artifacts
    reconcile-queue    re-enqueue queued jobs, fail stale running ones
    check-db           verify the database is reachable (SELECT 1)
    check-redis        verify Redis is reachable (PING)
    check-migrations   verify the DB schema is at the single Alembic head
    check-backup       verify a backup artifact exists, is non-empty and recent

Each operational command exits 0 on success and non-zero on failure so it can
drive a scheduler / healthcheck. Cleanup and reconcile are idempotent.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from datetime import datetime, timezone

from sqlalchemy import select, text

from app.core.config import settings
from app.core.constants import DEFAULT_STATUS_MAP, UserRole
from app.core.security import hash_password
from app.database.session import Base, SessionLocal, engine
from app.models.status_mapping import StatusMapping
from app.models.user import User

logger = logging.getLogger("bosla.cli")


def _configure_logging() -> None:
    """Structured single-line JSON logs on stderr; never carries secrets."""
    if logger.handlers:
        return
    handler = logging.StreamHandler(sys.stderr)

    class _JsonFormatter(logging.Formatter):
        def format(self, record: logging.LogRecord) -> str:
            payload = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "level": record.levelname,
                "command": getattr(record, "command", None),
                "message": record.getMessage(),
            }
            fields = getattr(record, "fields", None)
            if fields:
                payload.update(fields)
            return json.dumps(payload, ensure_ascii=False)

    handler.setFormatter(_JsonFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    logger.propagate = False


def _log(command: str, message: str, level: int = logging.INFO, **fields) -> None:
    logger.log(level, message, extra={"command": command, "fields": fields})


# --------------------------------------------------------------------------- #
# Setup commands (idempotent) — unchanged public behavior.
# --------------------------------------------------------------------------- #
def createdb() -> int:
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)
    print("[OK] tables created")
    return 0


def seed() -> int:
    import app.models  # noqa: F401
    db = SessionLocal()
    try:
        admin = db.execute(
            select(User).where(User.email == settings.FIRST_ADMIN_EMAIL)
        ).scalar_one_or_none()
        if not admin:
            db.add(User(
                name=settings.FIRST_ADMIN_NAME,
                email=settings.FIRST_ADMIN_EMAIL,
                password_hash=hash_password(settings.FIRST_ADMIN_PASSWORD),
                role=UserRole.ADMIN.value,
                is_active=True,
            ))
            # Email is not a secret; the password is never logged/printed.
            print(f"[OK] admin created: {settings.FIRST_ADMIN_EMAIL}")
        else:
            print("[--] admin already exists")

        existing = {r[0] for r in db.execute(select(StatusMapping.original_value)).all()}
        added = 0
        for original, normalized in DEFAULT_STATUS_MAP.items():
            if original not in existing:
                db.add(StatusMapping(original_value=original, normalized_status=normalized))
                added += 1
        db.commit()
        print(f"[OK] status mappings seeded (+{added})")
        return 0
    finally:
        db.close()


def demo() -> int:
    from app.services.demo_data import generate_and_import
    generate_and_import()
    return 0


def bootstrap_tenant() -> int:
    from app.services.tenant_bootstrap import bootstrap_default_tenant

    with SessionLocal() as db:
        organization, store, membership = bootstrap_default_tenant(db)
    print(
        "[OK] tenant bootstrap ready: "
        f"organization_id={organization.id}, store_id={store.id}, "
        f"membership_id={membership.id}"
    )
    return 0


# --------------------------------------------------------------------------- #
# Operational commands (Track I).
# --------------------------------------------------------------------------- #
def cleanup_sessions(args: argparse.Namespace) -> int:
    from app.services import auth_service

    keep_days = args.keep_days
    with SessionLocal() as db:
        removed = auth_service.cleanup_expired(db, keep_days=keep_days)
    _log("cleanup-sessions", "expired refresh sessions removed",
         removed=removed, keep_days=keep_days)
    return 0


def cleanup_jobs(_args: argparse.Namespace) -> int:
    from app.services import job_service

    with SessionLocal() as db:
        removed = job_service.cleanup_expired(db)
    _log("cleanup-jobs", "expired jobs and artifacts removed", removed=removed)
    return 0


def reconcile_queue(_args: argparse.Namespace) -> int:
    from app.core.queue import get_queue
    from app.services import job_service

    queue = get_queue()
    if queue is None:
        _log("reconcile-queue", "REDIS_URL not configured; nothing to reconcile",
             level=logging.ERROR)
        return 2

    def _requeue(pid: str) -> None:
        queue.enqueue(job_service.run_job, pid, job_timeout=60 * 30)

    with SessionLocal() as db:
        recovered = job_service.reconcile_orphans(db, requeue=_requeue)
    _log("reconcile-queue", "queue reconciled", recovered=recovered)
    return 0


def check_db(_args: argparse.Namespace) -> int:
    try:
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
    except Exception as exc:
        _log("check-db", "database unreachable", level=logging.ERROR,
             error=type(exc).__name__)
        return 1
    _log("check-db", "database reachable")
    return 0


def check_redis(_args: argparse.Namespace) -> int:
    if not settings.REDIS_URL:
        _log("check-redis", "REDIS_URL not configured", level=logging.ERROR)
        return 2
    try:
        from app.core.queue import _redis_connection

        _redis_connection().ping()
    except Exception as exc:
        _log("check-redis", "redis unreachable", level=logging.ERROR,
             error=type(exc).__name__)
        return 1
    _log("check-redis", "redis reachable")
    return 0


def check_migrations(_args: argparse.Namespace) -> int:
    """Exit 0 only when the DB is at the single Alembic head."""
    from alembic.config import Config
    from alembic.runtime.migration import MigrationContext
    from alembic.script import ScriptDirectory

    try:
        script = ScriptDirectory.from_config(Config("alembic.ini"))
        heads = script.get_heads()
        with engine.connect() as conn:
            current = MigrationContext.configure(conn).get_current_revision()
    except Exception as exc:
        _log("check-migrations", "could not read migration state",
             level=logging.ERROR, error=type(exc).__name__)
        return 1

    if len(heads) != 1:
        _log("check-migrations", "expected exactly one head",
             level=logging.ERROR, heads=list(heads))
        return 1
    head = heads[0]
    if current != head:
        _log("check-migrations", "schema is not at head",
             level=logging.ERROR, current=current, head=head)
        return 1
    _log("check-migrations", "schema at head", current=current, head=head)
    return 0


def check_backup(args: argparse.Namespace) -> int:
    """Verify a backup artifact exists, is non-empty and recent.

    Path resolution: --path, else $BOSLA_BACKUP_PATH. Does not inspect DB
    contents (restore drills do that) — this is a lightweight liveness check
    for a backup pipeline that a scheduler can alert on.
    """
    import os
    from pathlib import Path

    raw = args.path or os.environ.get("BOSLA_BACKUP_PATH")
    if not raw:
        _log("check-backup", "no backup path (--path or BOSLA_BACKUP_PATH)",
             level=logging.ERROR)
        return 2
    path = Path(raw)
    if not path.is_file():
        _log("check-backup", "backup file missing", level=logging.ERROR)
        return 1
    size = path.stat().st_size
    if size == 0:
        _log("check-backup", "backup file is empty", level=logging.ERROR)
        return 1
    age_hours = (datetime.now(timezone.utc).timestamp() - path.stat().st_mtime) / 3600
    if args.max_age_hours and age_hours > args.max_age_hours:
        _log("check-backup", "backup is stale", level=logging.ERROR,
             age_hours=round(age_hours, 1), max_age_hours=args.max_age_hours,
             size_bytes=size)
        return 1
    _log("check-backup", "backup present", size_bytes=size,
         age_hours=round(age_hours, 1))
    return 0


# --------------------------------------------------------------------------- #
# Dispatch
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("seed", "demo", "createdb", "bootstrap-tenant"):
        sub.add_parser(name)

    p = sub.add_parser("cleanup-sessions")
    p.add_argument("--keep-days", type=int, default=30)

    sub.add_parser("cleanup-jobs")
    sub.add_parser("reconcile-queue")
    sub.add_parser("check-db")
    sub.add_parser("check-redis")
    sub.add_parser("check-migrations")

    p = sub.add_parser("check-backup")
    p.add_argument("--path", default=None)
    p.add_argument("--max-age-hours", type=float, default=None)

    return parser


# Setup commands take no args; operational ones take the parsed namespace.
_NOARG = {
    "seed": seed,
    "demo": demo,
    "createdb": createdb,
    "bootstrap-tenant": bootstrap_tenant,
}
_OPS = {
    "cleanup-sessions": cleanup_sessions,
    "cleanup-jobs": cleanup_jobs,
    "reconcile-queue": reconcile_queue,
    "check-db": check_db,
    "check-redis": check_redis,
    "check-migrations": check_migrations,
    "check-backup": check_backup,
}


def main(argv: list[str] | None = None) -> int:
    _configure_logging()
    args = build_parser().parse_args(argv)
    if args.command in _NOARG:
        return _NOARG[args.command]() or 0
    return _OPS[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
