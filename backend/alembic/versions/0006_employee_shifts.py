"""add employee_shifts table (shift-based employee analytics)

Revision ID: 0006_employee_shifts
Revises: 0005_jobs
Create Date: 2026-07-24
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0006_employee_shifts"
down_revision = "0005_jobs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "employee_shifts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("employee_name", sa.String(length=255), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("start_dt", sa.DateTime(), nullable=False),
        sa.Column("end_dt", sa.DateTime(), nullable=False),
        sa.Column("shift_label", sa.String(length=100), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_employee_shifts_employee_name"), "employee_shifts", ["employee_name"], unique=False)
    op.create_index("ix_employee_shifts_date_employee", "employee_shifts", ["work_date", "employee_name"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_employee_shifts_date_employee", table_name="employee_shifts")
    op.drop_index(op.f("ix_employee_shifts_employee_name"), table_name="employee_shifts")
    op.drop_table("employee_shifts")
