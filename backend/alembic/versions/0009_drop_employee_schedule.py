"""Drop employee shift-schedule tables.

Employee Analytics no longer resolves INTEGRATION-brand attribution against a
stored recurring shift schedule — the report's own employee + date/time
filter stands in for that instead (see ``app.services.shift_engine`` /
``app.services.employee_service``). ``employee_schedules`` and
``employee_schedule_overrides`` (both empty — no schedule was ever
configured) are no longer read or written by the app.

``brand_recharge_settings``, ``employees.aliases`` and
``orders.employee_name_raw`` are untouched: MANUAL-brand name-based
attribution is unaffected by this change.

Revision ID: 0009_drop_employee_schedule
Revises: 0008_employee_shift_analytics
Create Date: 2026-07-26
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0009_drop_employee_schedule"
down_revision = "0008_employee_shift_analytics"
branch_labels = None
depends_on = None


def _json_type():
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.drop_index(op.f("ix_employee_schedule_overrides_employee_id"), table_name="employee_schedule_overrides")
    op.drop_table("employee_schedule_overrides")

    op.drop_index("ix_employee_schedules_employee_effective", table_name="employee_schedules")
    op.drop_index(op.f("ix_employee_schedules_employee_id"), table_name="employee_schedules")
    op.drop_table("employee_schedules")


def downgrade() -> None:
    op.create_table(
        "employee_schedules",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("employee_id", sa.Integer(), nullable=False),
        sa.Column("working_days", _json_type(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=False),
        sa.Column("end_time", sa.Time(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_employee_schedules_employee_id"), "employee_schedules", ["employee_id"], unique=False
    )
    op.create_index(
        "ix_employee_schedules_employee_effective", "employee_schedules",
        ["employee_id", "effective_from"], unique=False,
    )

    op.create_table(
        "employee_schedule_overrides",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("employee_id", sa.Integer(), nullable=False),
        sa.Column("work_date", sa.Date(), nullable=False),
        sa.Column("is_day_off", sa.Boolean(), nullable=False),
        sa.Column("start_time", sa.Time(), nullable=True),
        sa.Column("end_time", sa.Time(), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("employee_id", "work_date", name="uq_employee_override_date"),
    )
    op.create_index(
        op.f("ix_employee_schedule_overrides_employee_id"), "employee_schedule_overrides",
        ["employee_id"], unique=False,
    )
