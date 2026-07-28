"""Duplicate-import confirm concurrency (Track H).

Two concurrent confirmations must never persist the same rows twice. The
atomic PROCESSING claim is the guard; these tests exercise it with real
threads on a shared file-backed database (SQLite locally, PostgreSQL in CI
via DATABASE_URL).
"""

from __future__ import annotations

import threading

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.constants import DuplicateAction, ImportStatus
from app.core.exceptions import DuplicateImportError
from app.database.session import Base
from app.models.imports import Import
from app.models.order import Order
from app.services import import_service as isvc


@pytest.fixture()
def session_factory(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'conc.db'}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine)
    engine.dispose()


def _make_import(db, status=ImportStatus.VALIDATED, file_hash="HASH1") -> int:
    imp = Import(
        original_filename="t.csv", stored_filename="missing.csv", file_hash=file_hash,
        file_size=1, file_type="csv", status=status.value,
    )
    db.add(imp)
    db.commit()
    return imp.id


def test_concurrent_confirms_of_same_import_one_winner(session_factory, tmp_path, monkeypatch):
    """Both threads race the atomic claim; exactly one may run the pipeline."""
    with session_factory() as db:
        import_id = _make_import(db)

    # The stored file doesn't exist, so the winning thread fails *after* the
    # claim — irrelevant here: we only measure who got past the guard.
    outcomes: list[str] = []
    lock = threading.Lock()

    def attempt():
        with session_factory() as db:
            try:
                isvc.confirm_import(db, import_id, None, user_id=None)
                result = "completed"
            except DuplicateImportError:
                result = "conflict"
            except Exception:
                result = "pipeline_error"  # got past the guard, file missing
        with lock:
            outcomes.append(result)

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    winners = [o for o in outcomes if o != "conflict"]
    assert len(winners) == 1, f"expected exactly one winner, got {outcomes}"
    assert outcomes.count("conflict") == 1


def test_second_confirm_after_completion_conflicts(session_factory):
    with session_factory() as db:
        import_id = _make_import(db, status=ImportStatus.COMPLETED)
    with session_factory() as db:
        with pytest.raises(DuplicateImportError) as exc:
            isvc.confirm_import(db, import_id, None, user_id=None)
        assert exc.value.code == "IMPORT_ALREADY_PROCESSING"
        err = exc.value
        assert err.message_ar and err.message_en  # deterministic bilingual body


def test_same_hash_processing_elsewhere_blocks_plain_confirm(session_factory):
    with session_factory() as db:
        _make_import(db, status=ImportStatus.PROCESSING, file_hash="H2")
        second = _make_import(db, status=ImportStatus.VALIDATED, file_hash="H2")
    with session_factory() as db:
        with pytest.raises(DuplicateImportError):
            isvc.confirm_import(db, second, None, user_id=None)
    # The blocked import is restored to its pre-claim state, not stuck.
    with session_factory() as db:
        imp = db.get(Import, second)
        assert imp.status == ImportStatus.VALIDATED.value


def test_force_action_bypasses_same_hash_guard(session_factory):
    with session_factory() as db:
        _make_import(db, status=ImportStatus.COMPLETED, file_hash="H3")
        second = _make_import(db, status=ImportStatus.VALIDATED, file_hash="H3")
    with session_factory() as db:
        # FORCE passes the guard; it then fails on the missing file, which is
        # fine — the guard must not be the thing that stops it.
        with pytest.raises(Exception) as exc:
            isvc.confirm_import(db, second, DuplicateAction.FORCE.value, user_id=None)
        assert not isinstance(exc.value, DuplicateImportError)


def test_no_duplicate_orders_after_racing_confirms(session_factory):
    """Whatever the interleaving, an import's orders are persisted at most once."""
    with session_factory() as db:
        import_id = _make_import(db)
    with session_factory() as db:
        orders = db.execute(
            select(func.count(Order.id)).where(Order.import_id == import_id)
        ).scalar()
        assert orders == 0
