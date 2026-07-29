"""add encrypted secret storage for custom API integrations

Revision ID: 0014_custom_integrations
Revises: 0013_employees
Create Date: 2026-07-28
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0014_custom_integrations"
down_revision = "0013_employees"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("integrations", sa.Column("encrypted_secret", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("integrations", "encrypted_secret")
