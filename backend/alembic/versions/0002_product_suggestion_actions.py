"""add product suggestion actions

Tracks a user's decision (applied/dismissed) on a system-generated product
promotion suggestion. Absence of a row means "pending".

Revision ID: 0002_product_suggestion_actions
Revises: 0001_initial
Create Date: 2026-07-20
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_product_suggestion_actions"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "product_suggestion_actions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("product_name", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("acted_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.ForeignKeyConstraint(["acted_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_name", name="uq_product_suggestion_product"),
    )
    op.create_index(
        op.f("ix_product_suggestion_actions_product_name"),
        "product_suggestion_actions", ["product_name"], unique=False,
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_product_suggestion_actions_product_name"), table_name="product_suggestion_actions")
    op.drop_table("product_suggestion_actions")
