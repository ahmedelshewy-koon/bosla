"""Employee Shift Analytics v2: brand recharge types, recurring schedules,
date overrides, employee aliases, order.employee_name_raw.

Replaces the earlier ad-hoc ``employee_shifts`` prototype (one row per
manually-declared date+time window) with a model that matches the real
business rules: each brand has a fixed MANUAL/INTEGRATION recharge type
(``brand_recharge_settings``), employees have a versioned recurring weekly
schedule (``employee_schedules``) plus date-specific overrides/days off
(``employee_schedule_overrides``), and MANUAL-brand orders are attributed by
the employee name captured from the uploaded file
(``orders.employee_name_raw``). All three settings tables are effective-dated
so that editing them never rewrites the past (historical reports stay
stable) — see ``app.services.shift_engine``.

Revision ID: 0008_employee_shift_analytics
Revises: 0007_employees
Create Date: 2026-07-26
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0008_employee_shift_analytics"
down_revision = "0007_employees"
branch_labels = None
depends_on = None


def _json_type():
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    # The old ad-hoc shift prototype is superseded entirely by the tables below.
    op.drop_index("ix_employee_shifts_date_employee", table_name="employee_shifts")
    op.drop_index(op.f("ix_employee_shifts_employee_id"), table_name="employee_shifts")
    op.drop_table("employee_shifts")

    op.add_column(
        "employees",
        sa.Column("aliases", _json_type(), nullable=False, server_default=sa.text("'[]'")),
    )
    op.add_column("orders", sa.Column("employee_name_raw", sa.String(length=255), nullable=True))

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

    op.create_table(
        "brand_recharge_settings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("brand_name", sa.String(length=255), nullable=False),
        sa.Column("aliases", _json_type(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("recharge_type", sa.String(length=20), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("note", sa.String(length=500), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_brand_recharge_settings_brand_name"), "brand_recharge_settings", ["brand_name"], unique=False
    )
    op.create_index(
        "ix_brand_recharge_brand_effective", "brand_recharge_settings",
        ["brand_name", "effective_from"], unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_brand_recharge_brand_effective", table_name="brand_recharge_settings")
    op.drop_index(op.f("ix_brand_recharge_settings_brand_name"), table_name="brand_recharge_settings")
    op.drop_table("brand_recharge_settings")

    op.drop_index(op.f("ix_employee_schedule_overrides_employee_id"), table_name="employee_schedule_overrides")
    op.drop_table("employee_schedule_overrides")

    op.drop_index("ix_employee_schedules_employee_effective", table_name="employee_schedules")
    op.drop_index(op.f("ix_employee_schedules_employee_id"), table_name="employee_schedules")
    op.drop_table("employee_schedules")

    op.drop_column("orders", "employee_name_raw")
    op.drop_column("employees", "aliases")

    op.create_table(
        "employee_shifts",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("employee_id", sa.Integer(), nullable=False),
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
        sa.ForeignKeyConstraint(["employee_id"], ["employees.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_employee_shifts_employee_id"), "employee_shifts", ["employee_id"], unique=False)
    op.create_index("ix_employee_shifts_date_employee", "employee_shifts", ["work_date", "employee_id"], unique=False)
