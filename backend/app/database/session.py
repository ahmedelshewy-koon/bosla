"""SQLAlchemy engine / session factory and the declarative base."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker, with_loader_criteria

from app.core.config import settings
from app.core.store_scope import current_store_id
from app.database.store_scoped import StoreScopedMixin

engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=10,
    max_overflow=20,
    future=True,
)


if engine.dialect.name == "sqlite":
    # SQLite's default rollback-journal mode takes an exclusive lock on the
    # whole file for the duration of any write, blocking every other
    # connection (including reads) until it commits — under concurrent dev
    # traffic this serializes requests behind the 5s busy_timeout, repeatedly.
    # WAL lets readers proceed concurrently with a single writer.
    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_connection, _record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

SessionLocal = sessionmaker(
    bind=engine, autocommit=False, autoflush=False, expire_on_commit=False
)


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


@event.listens_for(Session, "do_orm_execute")
def _enforce_store_scope(execute_state) -> None:
    """Apply the verified request/worker store to every ORM read.

    Administrative tenant discovery uses non-store-scoped models and is not
    affected. Raw SQL is intentionally excluded and must not be used for sales
    access paths.
    """
    store_id = current_store_id()
    if store_id is None:
        return
    if execute_state.is_select or execute_state.is_update or execute_state.is_delete:
        execute_state.statement = execute_state.statement.options(
            with_loader_criteria(
                StoreScopedMixin,
                lambda model: model.store_id == store_id,
                include_aliases=True,
            )
        )


@event.listens_for(Session, "before_flush")
def _bind_new_rows_to_store(session: Session, _flush_context, _instances) -> None:
    store_id = current_store_id()
    if store_id is None:
        return
    for instance in session.new:
        if isinstance(instance, StoreScopedMixin):
            existing = getattr(instance, "store_id", None)
            if existing not in (None, store_id):
                raise ValueError("store-scoped row does not match the verified context")
            instance.store_id = store_id


def get_db() -> Generator:
    """FastAPI dependency that yields a scoped session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
