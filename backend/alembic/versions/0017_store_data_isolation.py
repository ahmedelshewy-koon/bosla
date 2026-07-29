"""Make sales, analytics, and store settings strictly store-scoped.

Revision ID: 0017_store_data_isolation
Revises: 0016_tenant_foundation
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0017_store_data_isolation"
down_revision = "0016_tenant_foundation"
branch_labels = None
depends_on = None

STORE_SCOPED_TABLES = (
    "imports",
    "source_rows",
    "customers",
    "orders",
    "order_items",
    "data_quality_issues",
    "product_suggestion_actions",
    "employees",
    "mapping_templates",
    "status_mappings",
    "jobs",
    "integrations",
    "oauth_states",
)

NAMING_CONVENTION = {
    "uq": "uq_%(table_name)s_%(column_0_name)s",
}


def _batch(table: str):
    return op.batch_alter_table(table, naming_convention=NAMING_CONVENTION)


def _unique_name(table: str, columns: list[str]) -> str:
    expected = set(columns)
    for constraint in sa.inspect(op.get_bind()).get_unique_constraints(table):
        if set(constraint.get("column_names") or []) == expected:
            return constraint.get("name") or f"uq_{table}_{columns[0]}"
    raise RuntimeError(f"expected unique constraint missing on {table}: {columns}")


def upgrade() -> None:
    for table in STORE_SCOPED_TABLES:
        with _batch(table) as batch:
            batch.add_column(sa.Column("store_id", sa.Integer(), nullable=True))
            batch.create_foreign_key(
                f"fk_{table}_store_id_stores",
                "stores",
                ["store_id"],
                ["id"],
                ondelete="RESTRICT",
            )

    op.add_column(
        "imports",
        sa.Column(
            "source_type",
            sa.String(length=32),
            server_default="MANUAL_UPLOAD",
            nullable=False,
        ),
    )
    op.create_index(
        "ix_imports_source_type", "imports", ["source_type"], unique=False
    )

    connection = op.get_bind()
    default_store_id = connection.execute(
        sa.text("SELECT id FROM stores ORDER BY id LIMIT 1")
    ).scalar_one_or_none()
    scoped_row_count = sum(
        connection.execute(sa.text(f"SELECT COUNT(*) FROM {table}")).scalar_one()
        for table in STORE_SCOPED_TABLES
    )
    if scoped_row_count and default_store_id is None:
        organization_id = connection.execute(
            sa.text("SELECT id FROM organizations ORDER BY id LIMIT 1")
        ).scalar_one_or_none()
        if organization_id is None:
            connection.execute(
                sa.text(
                    "INSERT INTO organizations (name, slug, is_active) "
                    "VALUES ('Legacy Organization', '__phase2_legacy__', true)"
                )
            )
            organization_id = connection.execute(
                sa.text(
                    "SELECT id FROM organizations "
                    "WHERE slug = '__phase2_legacy__'"
                )
            ).scalar_one()
        connection.execute(
            sa.text(
                "INSERT INTO stores "
                "(organization_id, name, slug, timezone, currency, is_active) "
                "VALUES (:organization_id, 'Legacy Store', "
                "'__phase2_legacy__', 'UTC', 'USD', true)"
            ),
            {"organization_id": organization_id},
        )
        default_store_id = connection.execute(
            sa.text(
                "SELECT id FROM stores "
                "WHERE organization_id = :organization_id "
                "AND slug = '__phase2_legacy__'"
            ),
            {"organization_id": organization_id},
        ).scalar_one()
        connection.execute(
            sa.text(
                "INSERT INTO organization_memberships "
                "(organization_id, user_id, role, is_active) "
                "SELECT :organization_id, users.id, 'admin', true "
                "FROM users "
                "WHERE users.role = 'admin' AND users.is_active = true "
                "AND NOT EXISTS ("
                "SELECT 1 FROM organization_memberships memberships "
                "WHERE memberships.organization_id = :organization_id "
                "AND memberships.user_id = users.id"
                ")"
            ),
            {"organization_id": organization_id},
        )
    if default_store_id is not None:
        for table in STORE_SCOPED_TABLES:
            connection.execute(
                sa.text(
                    f"UPDATE {table} SET store_id = :store_id "
                    "WHERE store_id IS NULL"
                ),
                {"store_id": default_store_id},
            )

    for table in STORE_SCOPED_TABLES:
        with _batch(table) as batch:
            batch.alter_column(
                "store_id", existing_type=sa.Integer(), nullable=False
            )
        op.create_index(
            f"ix_{table}_store_id", table, ["store_id"], unique=False
        )

    with _batch("customers") as batch:
        batch.drop_constraint("uq_customer_import_key", type_="unique")
        batch.create_unique_constraint(
            "uq_customer_store_key", ["store_id", "customer_key"]
        )
    op.drop_index("ix_customers_import_key", table_name="customers")
    op.create_index(
        "ix_customers_store_key",
        "customers",
        ["store_id", "customer_key"],
        unique=False,
    )
    with _batch("orders") as batch:
        batch.create_unique_constraint(
            "uq_orders_store_number", ["store_id", "order_number"]
        )

    with _batch("product_suggestion_actions") as batch:
        batch.drop_constraint(
            "uq_product_suggestion_product", type_="unique"
        )
        batch.create_unique_constraint(
            "uq_product_suggestion_store_product",
            ["store_id", "product_name"],
        )

    op.drop_index("ix_employees_name", table_name="employees")
    op.create_index("ix_employees_name", "employees", ["name"], unique=False)
    with _batch("employees") as batch:
        batch.create_unique_constraint(
            "uq_employees_store_name", ["store_id", "name"]
        )

    mapping_name_unique = _unique_name("mapping_templates", ["name"])
    with _batch("mapping_templates") as batch:
        batch.drop_constraint(
            mapping_name_unique, type_="unique"
        )
        batch.create_unique_constraint(
            "uq_mapping_templates_store_name", ["store_id", "name"]
        )

    with _batch("status_mappings") as batch:
        batch.drop_constraint("uq_status_original", type_="unique")
        batch.create_unique_constraint(
            "uq_status_store_original", ["store_id", "original_value"]
        )

    op.drop_index("ix_integrations_provider", table_name="integrations")
    op.create_index(
        "ix_integrations_provider", "integrations", ["provider"], unique=False
    )
    with _batch("integrations") as batch:
        batch.create_unique_constraint(
            "uq_integrations_store_provider", ["store_id", "provider"]
        )

    with op.batch_alter_table("imports") as batch:
        batch.alter_column(
            "source_type",
            existing_type=sa.String(length=32),
            server_default=None,
            nullable=False,
        )


def downgrade() -> None:
    with _batch("status_mappings") as batch:
        batch.drop_constraint("uq_status_store_original", type_="unique")
        batch.create_unique_constraint(
            "uq_status_original", ["original_value"]
        )

    with _batch("mapping_templates") as batch:
        batch.drop_constraint(
            "uq_mapping_templates_store_name", type_="unique"
        )
        batch.create_unique_constraint(
            "uq_mapping_templates_name", ["name"]
        )

    with _batch("employees") as batch:
        batch.drop_constraint("uq_employees_store_name", type_="unique")
    op.drop_index("ix_employees_name", table_name="employees")
    op.create_index("ix_employees_name", "employees", ["name"], unique=True)

    with _batch("product_suggestion_actions") as batch:
        batch.drop_constraint(
            "uq_product_suggestion_store_product", type_="unique"
        )
        batch.create_unique_constraint(
            "uq_product_suggestion_product", ["product_name"]
        )

    with _batch("orders") as batch:
        batch.drop_constraint("uq_orders_store_number", type_="unique")
    op.drop_index("ix_customers_store_key", table_name="customers")
    with _batch("customers") as batch:
        batch.drop_constraint("uq_customer_store_key", type_="unique")
        batch.create_unique_constraint(
            "uq_customer_import_key", ["import_id", "customer_key"]
        )
    op.create_index(
        "ix_customers_import_key",
        "customers",
        ["import_id", "customer_key"],
        unique=False,
    )

    with _batch("integrations") as batch:
        batch.drop_constraint(
            "uq_integrations_store_provider", type_="unique"
        )
    op.drop_index("ix_integrations_provider", table_name="integrations")
    op.create_index(
        "ix_integrations_provider", "integrations", ["provider"], unique=True
    )

    op.drop_index("ix_imports_source_type", table_name="imports")
    with op.batch_alter_table("imports") as batch:
        batch.drop_column("source_type")

    for table in reversed(STORE_SCOPED_TABLES):
        op.drop_index(f"ix_{table}_store_id", table_name=table)
        with _batch(table) as batch:
            batch.drop_constraint(
                f"fk_{table}_store_id_stores", type_="foreignkey"
            )
            batch.drop_column("store_id")
