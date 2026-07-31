"""Add store settings: company_name, image_url, api_url

Revision ID: 0023_store_settings
Revises: 0022_audit_security_monitoring
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0023_store_settings"
down_revision = "0022_audit_security_monitoring"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("stores") as batch:
        batch.add_column(sa.Column("company_name", sa.String(length=255), nullable=True))
        batch.add_column(sa.Column("image_url", sa.String(length=1024), nullable=True))
        batch.add_column(sa.Column("api_url", sa.String(length=1024), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("stores") as batch:
        batch.drop_column("api_url")
        batch.drop_column("image_url")
        batch.drop_column("company_name")
