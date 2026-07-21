"""Duplicate-draft prevention on re-upload (section 19).

Re-uploading the same file used to leave abandoned UPLOADED/PREVIEWED/VALIDATED
drafts piling up in the imports list. ``_supersede_stale_drafts`` now marks those
prior unfinished attempts as REPLACED, keeping only the newest — without ever
touching a COMPLETED import (which holds real data).
"""

from __future__ import annotations

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401 — registers every table on Base.metadata
from app.core.constants import ImportStatus
from app.database.session import Base
from app.models.imports import Import
from app.services import import_service as isvc


@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()


def _mk(db, status: ImportStatus, *, file_hash: str = "H", user_id: int = 1) -> Import:
    imp = Import(
        original_filename="t.xlsx", stored_filename="x", file_hash=file_hash,
        file_size=1, file_type="xlsx", status=status.value, created_by=user_id,
    )
    db.add(imp)
    db.flush()
    return imp


def test_new_upload_supersedes_unfinished_drafts(db):
    d1 = _mk(db, ImportStatus.PREVIEWED)
    d2 = _mk(db, ImportStatus.VALIDATED)
    completed = _mk(db, ImportStatus.COMPLETED)
    new = _mk(db, ImportStatus.UPLOADED)

    n = isvc._supersede_stale_drafts(db, "H", user_id=1, keep_id=new.id)

    assert n == 2
    assert d1.deleted_at is not None and d1.status == ImportStatus.REPLACED.value
    assert d2.deleted_at is not None and d2.status == ImportStatus.REPLACED.value
    assert completed.deleted_at is None  # real data is never superseded
    assert new.deleted_at is None        # the fresh upload survives


def test_supersede_scoped_to_same_user_and_hash(db):
    other_user = _mk(db, ImportStatus.PREVIEWED, user_id=2)
    other_file = _mk(db, ImportStatus.PREVIEWED, file_hash="OTHER", user_id=1)
    new = _mk(db, ImportStatus.UPLOADED, user_id=1)

    n = isvc._supersede_stale_drafts(db, "H", user_id=1, keep_id=new.id)

    assert n == 0
    assert other_user.deleted_at is None   # a different user's draft is left alone
    assert other_file.deleted_at is None    # a different file is left alone
