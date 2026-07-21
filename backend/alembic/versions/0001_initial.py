"""initial schema

Builds the full Namaa schema from the ORM metadata so the migration always
matches the models exactly. Subsequent changes should use ``alembic revision
--autogenerate`` for incremental diffs.

Revision ID: 0001_initial
Revises:
Create Date: 2026-01-01
"""
from __future__ import annotations

from alembic import op

from app.database.session import Base
import app.models  # noqa: F401  (registers all tables)

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
