"""File / import fingerprinting for duplicate protection (section 19)."""

from __future__ import annotations

import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import ImportStatus
from app.models.imports import Import


def file_hash(path: str) -> str:
    """SHA-256 of the file contents, streamed for large files."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def find_duplicate(db: Session, file_hash_value: str, exclude_id: int | None = None) -> Import | None:
    """Return a prior completed import with the same file hash, if any."""
    stmt = select(Import).where(
        Import.file_hash == file_hash_value,
        Import.deleted_at.is_(None),
        Import.status == ImportStatus.COMPLETED.value,
    )
    if exclude_id:
        stmt = stmt.where(Import.id != exclude_id)
    return db.execute(stmt.order_by(Import.id.desc())).scalars().first()
