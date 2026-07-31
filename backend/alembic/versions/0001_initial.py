"""initial schema

Frozen snapshot of the initial Bosla schema as explicit Alembic operations.
This migration must never depend on the live ORM metadata — later schema
changes belong in new incremental revisions (``alembic revision
--autogenerate``), so that upgrading from any historical revision keeps
working. ``product_suggestion_actions`` is intentionally absent here: it is
created by revision 0002.

Revision ID: 0001_initial
Revises:
Create Date: 2026-01-01
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

# JSON on SQLite, JSONB on PostgreSQL — mirrors app.database.types.JSONType
# as of this revision.
def _json_type():
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.alter_column(
            "alembic_version",
            "version_num",
            existing_type=sa.String(length=32),
            type_=sa.String(length=64),
            existing_nullable=False,
        )

    op.create_table(
        "status_mappings",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("original_value", sa.String(length=255), nullable=False),
        sa.Column("normalized_status", sa.String(length=32), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("original_value", name="uq_status_original"),
    )
    op.create_index(op.f("ix_status_mappings_original_value"), "status_mappings", ["original_value"], unique=False)

    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.Integer(), nullable=True),
        sa.Column("metadata", _json_type(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_audit_logs_action"), "audit_logs", ["action"], unique=False)

    op.create_table(
        "imports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("original_filename", sa.String(length=512), nullable=False),
        sa.Column("stored_filename", sa.String(length=512), nullable=False),
        sa.Column("file_hash", sa.String(length=64), nullable=False),
        sa.Column("file_size", sa.BigInteger(), nullable=False),
        sa.Column("file_type", sa.String(length=16), nullable=False),
        sa.Column("sheet_name", sa.String(length=255), nullable=True),
        sa.Column("header_row", sa.Integer(), nullable=True),
        sa.Column("mapping_json", _json_type(), nullable=True),
        sa.Column("settings_json", _json_type(), nullable=True),
        sa.Column("row_count", sa.Integer(), nullable=False),
        sa.Column("valid_row_count", sa.Integer(), nullable=False),
        sa.Column("issue_count", sa.Integer(), nullable=False),
        sa.Column("date_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("date_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("order_count", sa.Integer(), nullable=False),
        sa.Column("total_sales", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("duplicate_action", sa.String(length=32), nullable=True),
        sa.Column("duplicate_of_id", sa.Integer(), nullable=True),
        sa.Column("error_message", sa.String(length=1024), nullable=True),
        sa.Column("progress", sa.Integer(), nullable=False),
        sa.Column("progress_stage", sa.String(length=64), nullable=True),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["duplicate_of_id"], ["imports.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_imports_deleted_at"), "imports", ["deleted_at"], unique=False)
    op.create_index(op.f("ix_imports_file_hash"), "imports", ["file_hash"], unique=False)
    op.create_index(op.f("ix_imports_status"), "imports", ["status"], unique=False)

    op.create_table(
        "mapping_templates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("column_mapping", _json_type(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "customers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("import_id", sa.Integer(), nullable=False),
        sa.Column("customer_key", sa.String(length=255), nullable=False),
        sa.Column("customer_id", sa.String(length=255), nullable=True),
        sa.Column("display_name", sa.String(length=512), nullable=True),
        sa.Column("user_name", sa.String(length=512), nullable=True),
        sa.Column("customer_name", sa.String(length=512), nullable=True),
        sa.Column("mobile_original", sa.String(length=64), nullable=True),
        sa.Column("mobile_normalized", sa.String(length=32), nullable=True),
        sa.Column("first_purchase_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_purchase_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["import_id"], ["imports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("import_id", "customer_key", name="uq_customer_import_key"),
    )
    op.create_index(op.f("ix_customers_customer_key"), "customers", ["customer_key"], unique=False)
    op.create_index(op.f("ix_customers_import_id"), "customers", ["import_id"], unique=False)
    op.create_index("ix_customers_import_key", "customers", ["import_id", "customer_key"], unique=False)
    op.create_index(op.f("ix_customers_mobile_normalized"), "customers", ["mobile_normalized"], unique=False)

    op.create_table(
        "orders",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("import_id", sa.Integer(), nullable=False),
        sa.Column("order_number", sa.String(length=255), nullable=True),
        sa.Column("reference_number", sa.String(length=255), nullable=True),
        sa.Column("customer_key", sa.String(length=255), nullable=True),
        sa.Column("created_at_original", sa.String(length=255), nullable=True),
        sa.Column("created_at_parsed", sa.DateTime(timezone=True), nullable=True),
        sa.Column("has_valid_time", sa.Boolean(), nullable=False),
        sa.Column("order_status_original", sa.String(length=255), nullable=True),
        sa.Column("order_status_normalized", sa.String(length=32), nullable=False),
        sa.Column("payment_method", sa.String(length=255), nullable=True),
        sa.Column("payment_type", sa.String(length=255), nullable=True),
        sa.Column("payment_brand", sa.String(length=255), nullable=True),
        sa.Column("order_total", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("total_source", sa.String(length=16), nullable=False),
        sa.Column("total_calculation_mode", sa.String(length=32), nullable=True),
        sa.Column("total_cost", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("cost_source", sa.String(length=16), nullable=False),
        sa.Column("profit", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("profit_source", sa.String(length=16), nullable=False),
        sa.Column("total_qty", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("item_count", sa.Integer(), nullable=False),
        sa.Column("calculation_warning", sa.String(length=512), nullable=True),
        sa.Column("source_file", sa.String(length=512), nullable=True),
        sa.Column("source_sheet", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["import_id"], ["imports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_orders_created_at_parsed"), "orders", ["created_at_parsed"], unique=False)
    op.create_index(op.f("ix_orders_customer_key"), "orders", ["customer_key"], unique=False)
    op.create_index(op.f("ix_orders_deleted_at"), "orders", ["deleted_at"], unique=False)
    op.create_index("ix_orders_import_date", "orders", ["import_id", "created_at_parsed"], unique=False)
    op.create_index(op.f("ix_orders_import_id"), "orders", ["import_id"], unique=False)
    op.create_index("ix_orders_import_status", "orders", ["import_id", "order_status_normalized"], unique=False)
    op.create_index(op.f("ix_orders_order_number"), "orders", ["order_number"], unique=False)
    op.create_index(op.f("ix_orders_order_status_normalized"), "orders", ["order_status_normalized"], unique=False)
    op.create_index(op.f("ix_orders_payment_brand"), "orders", ["payment_brand"], unique=False)
    op.create_index(op.f("ix_orders_payment_method"), "orders", ["payment_method"], unique=False)
    op.create_index(op.f("ix_orders_payment_type"), "orders", ["payment_type"], unique=False)
    op.create_index(op.f("ix_orders_reference_number"), "orders", ["reference_number"], unique=False)
    op.create_index("ix_orders_vendor_lookup", "orders", ["import_id", "customer_key"], unique=False)

    op.create_table(
        "source_rows",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("import_id", sa.Integer(), nullable=False),
        sa.Column("sheet_name", sa.String(length=255), nullable=True),
        sa.Column("excel_row_number", sa.Integer(), nullable=False),
        sa.Column("raw_data", _json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["import_id"], ["imports.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_source_rows_import_id"), "source_rows", ["import_id"], unique=False)

    op.create_table(
        "data_quality_issues",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("import_id", sa.Integer(), nullable=False),
        sa.Column("source_row_id", sa.Integer(), nullable=True),
        sa.Column("order_id", sa.Integer(), nullable=True),
        sa.Column("order_number", sa.String(length=255), nullable=True),
        sa.Column("reference_number", sa.String(length=255), nullable=True),
        sa.Column("excel_row_number", sa.Integer(), nullable=True),
        sa.Column("sheet_name", sa.String(length=255), nullable=True),
        sa.Column("field_name", sa.String(length=64), nullable=True),
        sa.Column("original_value", sa.Text(), nullable=True),
        sa.Column("issue_type", sa.String(length=48), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("message_ar", sa.Text(), nullable=False),
        sa.Column("message_en", sa.Text(), nullable=False),
        sa.Column("is_resolved", sa.Boolean(), nullable=False),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("resolved_by", sa.Integer(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source_file", sa.String(length=512), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["import_id"], ["imports.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["resolved_by"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["source_row_id"], ["source_rows.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_data_quality_issues_field_name"), "data_quality_issues", ["field_name"], unique=False)
    op.create_index(op.f("ix_data_quality_issues_import_id"), "data_quality_issues", ["import_id"], unique=False)
    op.create_index(op.f("ix_data_quality_issues_issue_type"), "data_quality_issues", ["issue_type"], unique=False)
    op.create_index(op.f("ix_data_quality_issues_order_number"), "data_quality_issues", ["order_number"], unique=False)
    op.create_index(op.f("ix_data_quality_issues_severity"), "data_quality_issues", ["severity"], unique=False)
    op.create_index("ix_issues_import_field", "data_quality_issues", ["import_id", "field_name"], unique=False)
    op.create_index("ix_issues_import_severity", "data_quality_issues", ["import_id", "severity"], unique=False)

    op.create_table(
        "order_items",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("order_id", sa.Integer(), nullable=False),
        sa.Column("source_row_id", sa.Integer(), nullable=True),
        sa.Column("import_id", sa.Integer(), nullable=False),
        sa.Column("product_id", sa.String(length=255), nullable=True),
        sa.Column("product_name", sa.String(length=512), nullable=True),
        sa.Column("brand_name", sa.String(length=255), nullable=True),
        sa.Column("vendor_name", sa.String(length=255), nullable=True),
        sa.Column("coins_num", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("unit_price", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("cost_price", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("qty", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("line_total", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("cost_sold", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("profit", sa.Numeric(precision=18, scale=4), nullable=True),
        sa.Column("raw_data", _json_type(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["import_id"], ["imports.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["order_id"], ["orders.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["source_row_id"], ["source_rows.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_items_import_product", "order_items", ["import_id", "product_name"], unique=False)
    op.create_index("ix_items_import_vendor", "order_items", ["import_id", "vendor_name"], unique=False)
    op.create_index(op.f("ix_order_items_import_id"), "order_items", ["import_id"], unique=False)
    op.create_index(op.f("ix_order_items_order_id"), "order_items", ["order_id"], unique=False)
    op.create_index(op.f("ix_order_items_product_id"), "order_items", ["product_id"], unique=False)
    op.create_index(op.f("ix_order_items_product_name"), "order_items", ["product_name"], unique=False)
    op.create_index(op.f("ix_order_items_vendor_name"), "order_items", ["vendor_name"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_order_items_vendor_name"), table_name="order_items")
    op.drop_index(op.f("ix_order_items_product_name"), table_name="order_items")
    op.drop_index(op.f("ix_order_items_product_id"), table_name="order_items")
    op.drop_index(op.f("ix_order_items_order_id"), table_name="order_items")
    op.drop_index(op.f("ix_order_items_import_id"), table_name="order_items")
    op.drop_index("ix_items_import_vendor", table_name="order_items")
    op.drop_index("ix_items_import_product", table_name="order_items")
    op.drop_table("order_items")
    op.drop_index("ix_issues_import_severity", table_name="data_quality_issues")
    op.drop_index("ix_issues_import_field", table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_severity"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_order_number"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_issue_type"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_import_id"), table_name="data_quality_issues")
    op.drop_index(op.f("ix_data_quality_issues_field_name"), table_name="data_quality_issues")
    op.drop_table("data_quality_issues")
    op.drop_index(op.f("ix_source_rows_import_id"), table_name="source_rows")
    op.drop_table("source_rows")
    op.drop_index("ix_orders_vendor_lookup", table_name="orders")
    op.drop_index(op.f("ix_orders_reference_number"), table_name="orders")
    op.drop_index(op.f("ix_orders_payment_type"), table_name="orders")
    op.drop_index(op.f("ix_orders_payment_method"), table_name="orders")
    op.drop_index(op.f("ix_orders_payment_brand"), table_name="orders")
    op.drop_index(op.f("ix_orders_order_status_normalized"), table_name="orders")
    op.drop_index(op.f("ix_orders_order_number"), table_name="orders")
    op.drop_index("ix_orders_import_status", table_name="orders")
    op.drop_index(op.f("ix_orders_import_id"), table_name="orders")
    op.drop_index("ix_orders_import_date", table_name="orders")
    op.drop_index(op.f("ix_orders_deleted_at"), table_name="orders")
    op.drop_index(op.f("ix_orders_customer_key"), table_name="orders")
    op.drop_index(op.f("ix_orders_created_at_parsed"), table_name="orders")
    op.drop_table("orders")
    op.drop_index(op.f("ix_customers_mobile_normalized"), table_name="customers")
    op.drop_index("ix_customers_import_key", table_name="customers")
    op.drop_index(op.f("ix_customers_import_id"), table_name="customers")
    op.drop_index(op.f("ix_customers_customer_key"), table_name="customers")
    op.drop_table("customers")
    op.drop_table("mapping_templates")
    op.drop_index(op.f("ix_imports_status"), table_name="imports")
    op.drop_index(op.f("ix_imports_file_hash"), table_name="imports")
    op.drop_index(op.f("ix_imports_deleted_at"), table_name="imports")
    op.drop_table("imports")
    op.drop_index(op.f("ix_audit_logs_action"), table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_index(op.f("ix_users_email"), table_name="users")
    op.drop_table("users")
    op.drop_index(op.f("ix_status_mappings_original_value"), table_name="status_mappings")
    op.drop_table("status_mappings")
