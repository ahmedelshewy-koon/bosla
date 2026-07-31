"""Audit Trail & Security Monitoring (Phase 7): extend audit_logs, add
security_alerts.

Revision ID: 0022_audit_security_monitoring
Revises: 0021_secure_user_invitations

Backward-compatible and non-destructive: every new ``audit_logs`` column is
nullable (or carries a safe server default), no existing row is rewritten
beyond a best-effort backfill of ``category``/``organization_id``/
``target_user_id``/``store_id`` from data already present in that row's own
``metadata`` JSON (never inferred from other rows, never fabricated).
Legacy rows get ``severity='info'`` (a neutral default for already-completed,
historical actions) and ``result`` is left ``NULL`` — never backfilled to
``'success'``, since we have no reliable signal for events recorded before
this phase.
"""

from __future__ import annotations

import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0022_audit_security_monitoring"
down_revision = "0021_secure_user_invitations"
branch_labels = None
depends_on = None


def _json_type():
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


# Mirrors app.core.audit_taxonomy._LEGACY_CATEGORY_PREFIXES + the section-3
# taxonomy at the time this revision was written — a frozen snapshot, not a
# live import, per the same rule as 0001_initial's _json_type().
_CATEGORY_PREFIX_MAP: tuple[tuple[str, str], ...] = (
    ("login_", "authentication"), ("logout", "authentication"),
    ("refresh_", "authentication"), ("password_changed", "authentication"),
    ("account_activated", "authentication"), ("session_revoked", "authentication"),
    ("auth.", "authentication"),
    ("invitation_", "invitation"),
    ("user_created", "user_permission"), ("user_activated", "user_permission"),
    ("user_deactivated", "user_permission"), ("membership_", "user_permission"),
    ("store_membership_", "user_permission"), ("users.", "user_permission"),
    ("memberships.", "user_permission"),
    ("admin_store_access", "admin_access"), ("organization_switched", "admin_access"),
    ("store_switched", "admin_access"), ("permission_denied", "admin_access"),
    ("cross_scope_access_blocked", "admin_access"),
    ("import_", "import_data"), ("data_exported", "import_data"),
    ("data_quality_", "import_data"), ("duplicate_import_", "import_data"),
    ("import.", "import_data"),
    ("setting_changed", "settings_integration"), ("status_mapping_", "settings_integration"),
    ("mapping_template_", "settings_integration"), ("integration_", "settings_integration"),
    ("ga4.", "settings_integration"), ("stores.", "settings_integration"),
    ("organizations.", "settings_integration"),
)


def _category_for(action: str) -> str | None:
    for prefix, category in _CATEGORY_PREFIX_MAP:
        if action.startswith(prefix):
            return category
    return None


def upgrade() -> None:
    with op.batch_alter_table("audit_logs") as batch:
        batch.add_column(sa.Column("target_user_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("organization_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("store_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("category", sa.String(length=32), nullable=True))
        batch.add_column(
            sa.Column("severity", sa.String(length=16), nullable=False, server_default="info")
        )
        batch.add_column(sa.Column("result", sa.String(length=16), nullable=True))
        batch.add_column(sa.Column("ip_address", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("user_agent", sa.String(length=512), nullable=True))
        batch.add_column(sa.Column("request_id", sa.String(length=64), nullable=True))
        batch.add_column(sa.Column("session_id", sa.String(length=64), nullable=True))
        batch.create_foreign_key(
            "fk_audit_logs_target_user", "users", ["target_user_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_audit_logs_organization", "organizations", ["organization_id"], ["id"], ondelete="SET NULL",
        )
        batch.create_foreign_key(
            "fk_audit_logs_store", "stores", ["store_id"], ["id"], ondelete="SET NULL",
        )

    op.create_index("ix_audit_logs_entity", "audit_logs", ["entity_type", "entity_id"])
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"])
    op.create_index("ix_audit_logs_target_user_id", "audit_logs", ["target_user_id"])
    op.create_index("ix_audit_logs_organization_id", "audit_logs", ["organization_id"])
    op.create_index("ix_audit_logs_store_id", "audit_logs", ["store_id"])
    op.create_index("ix_audit_logs_category", "audit_logs", ["category"])
    op.create_index("ix_audit_logs_severity", "audit_logs", ["severity"])
    op.create_index("ix_audit_logs_result", "audit_logs", ["result"])
    op.create_index("ix_audit_logs_request_id", "audit_logs", ["request_id"])
    op.create_index("ix_audit_logs_organization_created", "audit_logs", ["organization_id", "created_at"])
    op.create_index("ix_audit_logs_store_created", "audit_logs", ["store_id", "created_at"])
    op.create_index("ix_audit_logs_action_created", "audit_logs", ["action", "created_at"])
    op.create_index("ix_audit_logs_severity_created", "audit_logs", ["severity", "created_at"])
    op.create_index("ix_audit_logs_result_created", "audit_logs", ["result", "created_at"])
    op.create_index("ix_audit_logs_actor_created", "audit_logs", ["user_id", "created_at"])

    # --- Best-effort backfill for existing rows (bounded: one pass, this
    # table is small pre-Phase-7 — never destructive, never fabricates a
    # value that wasn't already recoverable from the row itself). ---
    conn = op.get_bind()
    audit_logs = sa.table(
        "audit_logs",
        sa.column("id", sa.Integer()),
        sa.column("action", sa.String()),
        sa.column("metadata", _json_type()),
        sa.column("category", sa.String()),
        sa.column("organization_id", sa.Integer()),
        sa.column("target_user_id", sa.Integer()),
        sa.column("store_id", sa.Integer()),
    )
    rows = conn.execute(
        sa.select(audit_logs.c.id, audit_logs.c.action, audit_logs.c.metadata)
    ).fetchall()
    for row_id, action, metadata in rows:
        if isinstance(metadata, str):  # SQLite may hand back the raw JSON text
            try:
                metadata = json.loads(metadata)
            except (TypeError, ValueError):
                metadata = None
        metadata = metadata or {}
        values: dict[str, object] = {}
        category = _category_for(action)
        if category:
            values["category"] = category
        org_id = metadata.get("organization_id")
        if isinstance(org_id, int):
            values["organization_id"] = org_id
        target_id = metadata.get("target_user_id")
        if isinstance(target_id, int):
            values["target_user_id"] = target_id
        store_id = metadata.get("store_id")
        if isinstance(store_id, int):
            values["store_id"] = store_id
        if values:
            conn.execute(audit_logs.update().where(audit_logs.c.id == row_id).values(**values))

    op.create_table(
        "security_alerts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("alert_type", sa.String(length=64), nullable=False),
        sa.Column("severity", sa.String(length=16), nullable=False),
        sa.Column("status", sa.String(length=16), server_default="open", nullable=False),
        sa.Column("organization_id", sa.Integer(), nullable=True),
        sa.Column("store_id", sa.Integer(), nullable=True),
        sa.Column("actor_user_id", sa.Integer(), nullable=True),
        sa.Column("related_audit_event_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.String(length=2000), nullable=False),
        sa.Column("metadata", _json_type(), nullable=True),
        sa.Column("detected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_count", sa.Integer(), server_default="1", nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("acknowledged_by_id", sa.Integer(), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by_id", sa.Integer(), nullable=True),
        sa.Column("dismissed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dismissed_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["organization_id"], ["organizations.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["store_id"], ["stores.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["related_audit_event_id"], ["audit_logs.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["acknowledged_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["resolved_by_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["dismissed_by_id"], ["users.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_security_alerts_alert_type", "security_alerts", ["alert_type"])
    op.create_index("ix_security_alerts_severity", "security_alerts", ["severity"])
    op.create_index("ix_security_alerts_status", "security_alerts", ["status"])
    op.create_index("ix_security_alerts_organization_id", "security_alerts", ["organization_id"])
    op.create_index("ix_security_alerts_store_id", "security_alerts", ["store_id"])
    op.create_index("ix_security_alerts_actor_user_id", "security_alerts", ["actor_user_id"])
    op.create_index("ix_security_alerts_org_status", "security_alerts", ["organization_id", "status"])
    op.create_index("ix_security_alerts_store_status", "security_alerts", ["store_id", "status"])
    op.create_index("ix_security_alerts_detected_at", "security_alerts", ["detected_at"])
    op.create_index(
        "ix_security_alerts_dedup", "security_alerts",
        ["alert_type", "actor_user_id", "organization_id", "store_id"],
    )


def downgrade() -> None:
    op.drop_table("security_alerts")

    for index in (
        "ix_audit_logs_actor_created", "ix_audit_logs_result_created",
        "ix_audit_logs_severity_created", "ix_audit_logs_action_created",
        "ix_audit_logs_store_created", "ix_audit_logs_organization_created",
        "ix_audit_logs_request_id", "ix_audit_logs_result", "ix_audit_logs_severity",
        "ix_audit_logs_category", "ix_audit_logs_store_id", "ix_audit_logs_organization_id",
        "ix_audit_logs_target_user_id", "ix_audit_logs_created_at", "ix_audit_logs_entity",
    ):
        op.drop_index(index, table_name="audit_logs")

    with op.batch_alter_table("audit_logs") as batch:
        batch.drop_constraint("fk_audit_logs_store", type_="foreignkey")
        batch.drop_constraint("fk_audit_logs_organization", type_="foreignkey")
        batch.drop_constraint("fk_audit_logs_target_user", type_="foreignkey")
        batch.drop_column("session_id")
        batch.drop_column("request_id")
        batch.drop_column("user_agent")
        batch.drop_column("ip_address")
        batch.drop_column("result")
        batch.drop_column("severity")
        batch.drop_column("category")
        batch.drop_column("store_id")
        batch.drop_column("organization_id")
        batch.drop_column("target_user_id")
