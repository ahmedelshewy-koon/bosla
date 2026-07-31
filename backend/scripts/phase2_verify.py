"""Emit Phase 2 acceptance evidence without credentials."""

from __future__ import annotations

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

import app.models  # noqa: F401
from app.database.session import Base, engine
from app.main import app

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


def main() -> int:
    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"target_metadata": Base.metadata}
        )
        dialect = connection.dialect.name
        database = connection.execute(text("SELECT current_database()")).scalar_one()
        revision = context.get_current_revision()
        drift = compare_metadata(context, Base.metadata)
        counts = {
            table: connection.execute(
                text(f"SELECT COUNT(*) FROM {table}")
            ).scalar_one()
            for table in (
                "imports",
                "orders",
                "customers",
                "users",
                "organizations",
                "stores",
                "organization_memberships",
            )
        }
        user_states = [
            tuple(row)
            for row in connection.execute(
                text(
                    "SELECT role, is_active, COUNT(*) FROM users "
                    "GROUP BY role, is_active ORDER BY role, is_active"
                )
            )
        ]
        membership_states = [
            tuple(row)
            for row in connection.execute(
                text(
                    "SELECT role, is_active, COUNT(*) "
                    "FROM organization_memberships "
                    "GROUP BY role, is_active ORDER BY role, is_active"
                )
            )
        ]
        inspector = inspect(connection)
        required_store_ids = {
            table: next(
                column for column in inspector.get_columns(table)
                if column["name"] == "store_id"
            )["nullable"]
            for table in STORE_SCOPED_TABLES
        }

    with TestClient(app) as client:
        health_status = client.get("/api/health").status_code
        ready_status = client.get("/api/health/ready").status_code

    evidence = {
        "dialect": dialect,
        "database": database,
        "revision": revision,
        "schema_drift_count": len(drift),
        "counts": counts,
        "user_role_status_counts": user_states,
        "membership_role_status_counts": membership_states,
        "store_id_nullable": required_store_ids,
        "health_status": health_status,
        "ready_status": ready_status,
    }
    print(evidence)
    passed = (
        dialect == "postgresql"
        and database == "bosla_fresh"
        and revision == "0017_store_data_isolation"
        and not drift
        and counts
        == {
            "imports": 0,
            "orders": 0,
            "customers": 0,
            "users": 1,
            "organizations": 1,
            "stores": 1,
            "organization_memberships": 1,
        }
        and user_states == [("admin", True, 1)]
        and membership_states == [("admin", True, 1)]
        and not any(required_store_ids.values())
        and health_status == 200
        and ready_status == 200
    )
    if not passed:
        raise SystemExit("Phase 2 final verification failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
