"""GA4 OAuth reporting integration: encrypted-token columns + CSRF state table

Revision ID: 0012_ga4_oauth
Revises: 0011_integrations
Create Date: 2026-07-27
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0012_ga4_oauth"
down_revision = "0011_integrations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("integrations", sa.Column("encrypted_refresh_token", sa.Text(), nullable=True))
    op.add_column("integrations", sa.Column("google_account_email", sa.String(length=255), nullable=True))
    op.add_column("integrations", sa.Column("ga4_account_id", sa.String(length=64), nullable=True))
    op.add_column("integrations", sa.Column("ga4_property_id", sa.String(length=64), nullable=True))
    op.add_column("integrations", sa.Column("site_domain", sa.String(length=255), nullable=True))
    op.add_column("integrations", sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "oauth_states",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("provider", sa.String(length=64), nullable=False),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("(CURRENT_TIMESTAMP)"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_oauth_states_state_hash"), "oauth_states", ["state_hash"], unique=True)


def downgrade() -> None:
    op.drop_index(op.f("ix_oauth_states_state_hash"), table_name="oauth_states")
    op.drop_table("oauth_states")

    op.drop_column("integrations", "last_sync_at")
    op.drop_column("integrations", "site_domain")
    op.drop_column("integrations", "ga4_property_id")
    op.drop_column("integrations", "ga4_account_id")
    op.drop_column("integrations", "google_account_email")
    op.drop_column("integrations", "encrypted_refresh_token")
