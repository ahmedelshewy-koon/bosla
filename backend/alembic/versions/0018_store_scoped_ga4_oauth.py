"""Harden store-scoped GA4 OAuth metadata and redirect binding.

Revision ID: 0018_store_scoped_ga4_oauth
Revises: 0017_store_data_isolation
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0018_store_scoped_ga4_oauth"
down_revision = "0017_store_data_isolation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "integrations",
        sa.Column("google_subject_id", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "integrations",
        sa.Column("ga4_property_name", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "oauth_states",
        sa.Column("redirect_uri_hash", sa.String(length=64), nullable=True),
    )
    op.execute(
        "UPDATE oauth_states SET redirect_uri_hash = '__legacy__' "
        "WHERE redirect_uri_hash IS NULL"
    )
    with op.batch_alter_table("oauth_states") as batch:
        batch.alter_column(
            "redirect_uri_hash",
            existing_type=sa.String(length=64),
            nullable=False,
        )
    op.create_index(
        "ix_oauth_states_store_provider_expiry",
        "oauth_states",
        ["store_id", "provider", "expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_oauth_states_store_provider_expiry",
        table_name="oauth_states",
    )
    with op.batch_alter_table("oauth_states") as batch:
        batch.drop_column("redirect_uri_hash")
    op.drop_column("integrations", "ga4_property_name")
    op.drop_column("integrations", "google_subject_id")
