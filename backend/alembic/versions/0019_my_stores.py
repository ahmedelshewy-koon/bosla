"""Add local store workspace metadata and organization-scoped domains.

Revision ID: 0019_my_stores
Revises: 0018_store_scoped_ga4_oauth
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0019_my_stores"
down_revision = "0018_store_scoped_ga4_oauth"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "stores",
        sa.Column("platform", sa.String(length=32), server_default="custom", nullable=False),
    )
    op.add_column(
        "stores",
        sa.Column("country", sa.String(length=2), server_default="SA", nullable=False),
    )
    with op.batch_alter_table("stores") as batch:
        batch.create_unique_constraint(
            "uq_stores_organization_domain", ["organization_id", "domain"]
        )


def downgrade() -> None:
    with op.batch_alter_table("stores") as batch:
        batch.drop_constraint("uq_stores_organization_domain", type_="unique")
    op.drop_column("stores", "country")
    op.drop_column("stores", "platform")
