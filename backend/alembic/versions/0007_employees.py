"""add employees master table; repoint employee_shifts to employee_id

Backfills one ``employees`` row per distinct existing
``employee_shifts.employee_name`` value, repoints every shift at its new
``employee_id``, then drops the old free-text column. Shift-window attribution
itself is unchanged — only the identity key moves from a string to a stable id.

Revision ID: 0007_employees
Revises: 0006_employee_shifts
Create Date: 2026-07-25
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0007_employees"
down_revision = "0006_employee_shifts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "employees",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("employee_code", sa.String(length=64), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_employees_name"), "employees", ["name"], unique=True)
    op.create_index(op.f("ix_employees_employee_code"), "employees", ["employee_code"], unique=True)

    bind = op.get_bind()
    name_to_id = _backfill_employees(bind)

    with op.batch_alter_table("employee_shifts") as batch:
        batch.add_column(sa.Column("employee_id", sa.Integer(), nullable=True))

    _repoint_shifts(bind, name_to_id)

    with op.batch_alter_table("employee_shifts") as batch:
        batch.alter_column("employee_id", existing_type=sa.Integer(), nullable=False)
        batch.drop_index("ix_employee_shifts_date_employee")
        batch.drop_index(op.f("ix_employee_shifts_employee_name"))
        batch.drop_column("employee_name")
        batch.create_index(op.f("ix_employee_shifts_employee_id"), ["employee_id"], unique=False)
        batch.create_index("ix_employee_shifts_date_employee", ["work_date", "employee_id"], unique=False)
        batch.create_foreign_key(
            "fk_employee_shifts_employee_id", "employees", ["employee_id"], ["id"], ondelete="RESTRICT"
        )


def _backfill_employees(bind) -> dict[str, int]:
    names = [
        r[0] for r in bind.execute(sa.text("SELECT DISTINCT employee_name FROM employee_shifts"))
    ]
    name_to_id: dict[str, int] = {}
    for name in names:
        bind.execute(
            sa.text(
                "INSERT INTO employees (name, is_active, created_at, updated_at) "
                "VALUES (:name, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            ).bindparams(name=name)
        )
        name_to_id[name] = bind.execute(
            sa.text("SELECT id FROM employees WHERE name = :name").bindparams(name=name)
        ).scalar_one()
    return name_to_id


def _repoint_shifts(bind, name_to_id: dict[str, int]) -> None:
    stmt = sa.text("UPDATE employee_shifts SET employee_id = :eid WHERE employee_name = :name")
    for name, eid in name_to_id.items():
        bind.execute(stmt, {"eid": eid, "name": name})


def downgrade() -> None:
    with op.batch_alter_table("employee_shifts") as batch:
        batch.add_column(sa.Column("employee_name", sa.String(length=255), nullable=True))

    bind = op.get_bind()
    bind.execute(sa.text(
        "UPDATE employee_shifts SET employee_name = ("
        "SELECT employees.name FROM employees WHERE employees.id = employee_shifts.employee_id"
        ")"
    ))

    with op.batch_alter_table("employee_shifts") as batch:
        batch.alter_column("employee_name", existing_type=sa.String(length=255), nullable=False)
        batch.drop_constraint("fk_employee_shifts_employee_id", type_="foreignkey")
        batch.drop_index("ix_employee_shifts_date_employee")
        batch.drop_index(op.f("ix_employee_shifts_employee_id"))
        batch.drop_column("employee_id")
        batch.create_index(op.f("ix_employee_shifts_employee_name"), ["employee_name"], unique=False)
        batch.create_index("ix_employee_shifts_date_employee", ["work_date", "employee_name"], unique=False)

    op.drop_index(op.f("ix_employees_employee_code"), table_name="employees")
    op.drop_index(op.f("ix_employees_name"), table_name="employees")
    op.drop_table("employees")
