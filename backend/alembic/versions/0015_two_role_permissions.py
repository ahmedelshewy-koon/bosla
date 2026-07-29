"""Restrict user accounts to admin and viewer roles.

Revision ID: 0015_two_role_permissions
Revises: 0014_custom_integrations
"""

from alembic import op


revision = "0015_two_role_permissions"
down_revision = "0014_custom_integrations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("UPDATE users SET role = 'viewer' WHERE role = 'analyst'")


def downgrade() -> None:
    pass
