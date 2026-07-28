"""Track I: operational CLI commands — exit codes and idempotency."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app import cli
from app.core.config import settings
from app.database.session import Base
from app.models.job import Job
from app.models.refresh_session import RefreshSession
from app.models.user import User


def _now() -> datetime:
    return datetime.now(timezone.utc)


@pytest.fixture()
def db_env(tmp_path, monkeypatch):
    """A tmp SQLite DB wired into the CLI's SessionLocal/engine."""
    engine = create_engine(f"sqlite:///{tmp_path / 'cli.db'}")
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)
    monkeypatch.setattr(cli, "SessionLocal", TestSession)
    monkeypatch.setattr(cli, "engine", engine)
    with TestSession() as db:
        db.add(User(name="U", email="u@example.com", password_hash="x",
                    role="admin", is_active=True))
        db.commit()
    return TestSession


# --------------------------------------------------------------------------- #
# Connectivity / config checks
# --------------------------------------------------------------------------- #
def test_check_db_ok(db_env):
    assert cli.main(["check-db"]) == 0


def test_check_db_failure(monkeypatch):
    class Boom:
        def __call__(self):  # SessionLocal() -> context manager
            raise RuntimeError("no db")

    monkeypatch.setattr(cli, "SessionLocal", Boom())
    assert cli.main(["check-db"]) == 1


def test_check_redis_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "REDIS_URL", None)
    assert cli.main(["check-redis"]) == 2


def test_reconcile_queue_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "REDIS_URL", None)
    assert cli.main(["reconcile-queue"]) == 2


def test_check_migrations_not_at_head(db_env):
    # create_all() bypasses Alembic stamping, so current != head.
    assert cli.main(["check-migrations"]) == 1


# --------------------------------------------------------------------------- #
# Backup verification
# --------------------------------------------------------------------------- #
def test_check_backup_missing_path():
    assert cli.main(["check-backup"]) == 2


def test_check_backup_missing_file(tmp_path):
    assert cli.main(["check-backup", "--path", str(tmp_path / "nope.dump")]) == 1


def test_check_backup_empty(tmp_path):
    p = tmp_path / "empty.dump"
    p.write_bytes(b"")
    assert cli.main(["check-backup", "--path", str(p)]) == 1


def test_check_backup_present(tmp_path):
    p = tmp_path / "ok.dump"
    p.write_bytes(b"PGDMP fake backup")
    assert cli.main(["check-backup", "--path", str(p)]) == 0


def test_check_backup_stale(tmp_path):
    import os

    p = tmp_path / "old.dump"
    p.write_bytes(b"data")
    old = _now().timestamp() - 48 * 3600
    os.utime(p, (old, old))
    assert cli.main(["check-backup", "--path", str(p), "--max-age-hours", "24"]) == 1


# --------------------------------------------------------------------------- #
# Cleanup — idempotent
# --------------------------------------------------------------------------- #
def test_cleanup_sessions_idempotent(db_env):
    with db_env() as db:
        db.add(RefreshSession(
            user_id=1, family_id="fam-1", token_hash="h" * 64,
            created_at=_now() - timedelta(days=60),
            expires_at=_now() - timedelta(days=60),  # expired well past keep-days
        ))
        db.commit()

    assert cli.main(["cleanup-sessions", "--keep-days", "30"]) == 0
    with db_env() as db:
        assert db.query(RefreshSession).count() == 0
    # Rerun deletes nothing and still succeeds.
    assert cli.main(["cleanup-sessions", "--keep-days", "30"]) == 0


def test_cleanup_jobs_idempotent(db_env):
    with db_env() as db:
        db.add(Job(public_id="p1", type="export", status="completed", progress=100,
                   expires_at=_now() - timedelta(hours=1)))
        db.commit()

    assert cli.main(["cleanup-jobs"]) == 0
    with db_env() as db:
        assert db.query(Job).count() == 0
    assert cli.main(["cleanup-jobs"]) == 0


# --------------------------------------------------------------------------- #
# Dispatch
# --------------------------------------------------------------------------- #
def test_parser_accepts_all_commands():
    parser = cli.build_parser()
    for cmd in ("seed", "demo", "createdb", "cleanup-sessions", "cleanup-jobs",
                "reconcile-queue", "check-db", "check-redis", "check-migrations",
                "check-backup"):
        assert parser.parse_args([cmd]).command == cmd


def test_missing_command_exits_nonzero():
    with pytest.raises(SystemExit) as exc:
        cli.main([])
    assert exc.value.code != 0
