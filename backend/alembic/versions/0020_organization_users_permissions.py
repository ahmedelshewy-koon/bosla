"""Organization users and per-store permissions.

Revision ID: 0020_org_users_permissions
Revises: 0019_my_stores
"""

from alembic import op
import sqlalchemy as sa

revision = "0020_org_users_permissions"
down_revision = "0019_my_stores"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("users") as batch:
        batch.add_column(sa.Column("last_login_at", sa.DateTime(timezone=True)))
        batch.add_column(sa.Column("created_by_id", sa.Integer()))
        batch.create_foreign_key(
            "fk_users_created_by", "users", ["created_by_id"], ["id"],
            ondelete="SET NULL",
        )
    op.create_table(
        "store_memberships",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("store_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("granted_by_id", sa.Integer()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["granted_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("store_id", "user_id", name="uq_store_memberships_store_user"),
        sa.CheckConstraint("role IN ('admin','analyst','viewer')", name="ck_store_memberships_role"),
    )
    op.create_index("ix_store_memberships_store_id", "store_memberships", ["store_id"])
    op.create_index("ix_store_memberships_user_id", "store_memberships", ["user_id"])
    op.create_index("ix_store_memberships_active", "store_memberships", ["is_active"])
    # Compatibility backfill: existing organization members keep access.
    op.execute("""
        INSERT INTO store_memberships
            (store_id, user_id, role, is_active, created_at, updated_at)
        SELECT s.id, om.user_id,
               CASE WHEN om.role = 'admin' THEN 'admin' ELSE 'viewer' END,
               om.is_active, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
        FROM organization_memberships om
        JOIN stores s ON s.organization_id = om.organization_id
    """)


def downgrade() -> None:
    op.drop_table("store_memberships")
    with op.batch_alter_table("users") as batch:
        batch.drop_constraint("fk_users_created_by", type_="foreignkey")
        batch.drop_column("created_by_id")
        batch.drop_column("last_login_at")
