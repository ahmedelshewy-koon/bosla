"""Remove Employee Shift Analytics entirely.

The feature (employees master table, brand recharge types,
``orders.employee_name_raw``) is being retired — there is no reliable
shift/attendance data source to attribute orders by, so the
MANUAL/INTEGRATION attribution model never had enough signal to resolve most
orders. ``0006``-``0009`` are left in place as history; this migration
reverses their net schema effect going forward.

Revision ID: 0010_remove_employee_shift_analytics
Revises: 0009_drop_employee_schedule
Create Date: 2026-07-26
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0010_remove_employee_shift_analytics"
down_revision = "0009_drop_employee_schedule"
branch_labels = None
depends_on = None


def _json_type():
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.drop_column("orders", "employee_name_raw")

    op.drop_index("ix_brand_recharge_brand_effective", table_name="brand_recharge_settings")
    op.drop_index(op.f("ix_brand_recharge_settings_brand_name"), table_name="brand_recharge_settings")
    op.drop_table("brand_recharge_settings")

    op.drop_index(op.f("ix_employees_employee_code"), table_name="employees")
    op.drop_index(op.f("ix_employees_name"), table_name="employees")
    op.drop_table("employees")


def downgrade() -> None:
    op.create_table(
        "employees",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("employee_code", sa.String(length=64), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("aliases", _json_type(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_employees_name"), "employees", ["name"], unique=True)
    op.create_index(op.f("ix_employees_employee_code"), "employees", ["employee_code"], unique=True)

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

    op.add_column("orders", sa.Column("employee_name_raw", sa.String(length=255), nullable=True))
