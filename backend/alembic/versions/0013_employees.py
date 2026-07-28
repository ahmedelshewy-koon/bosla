"""add employees table (label-only, no order attribution)

Revision ID: 0013_employees
Revises: 0012_ga4_oauth
Create Date: 2026-07-27
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0013_employees"
down_revision = "0012_ga4_oauth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "employees",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_employees_name"), "employees", ["name"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_employees_name"), table_name="employees")
    op.drop_table("employees")
