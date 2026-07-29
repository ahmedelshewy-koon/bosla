"""Emit the final Phase 1 acceptance evidence without credentials."""

from __future__ import annotations

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import text

import app.models  # noqa: F401
from app.database.session import Base, engine
from app.main import app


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
        "health_status": health_status,
        "ready_status": ready_status,
    }
    print(evidence)
    expected_counts = {
        "imports": 0,
        "orders": 0,
        "customers": 0,
        "users": 1,
        "organizations": 1,
        "stores": 1,
        "organization_memberships": 1,
    }
    passed = (
        dialect == "postgresql"
        and database == "bosla_fresh"
        and revision == "0016_tenant_foundation"
        and not drift
        and counts == expected_counts
        and user_states == [("admin", True, 1)]
        and membership_states == [("admin", True, 1)]
        and health_status == 200
        and ready_status == 200
    )
    if not passed:
        raise SystemExit("Phase 1 final verification failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
