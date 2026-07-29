"""Emit Phase 4 acceptance evidence without credentials or data mutation."""

from __future__ import annotations

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import text

import app.models  # noqa: F401
from app.core.config import settings
from app.database.session import Base, engine
from app.main import app


def main() -> int:
    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection, opts={"target_metadata": Base.metadata}
        )
        evidence = {
            "dialect": connection.dialect.name,
            "database": connection.execute(text("SELECT current_database()")).scalar_one(),
            "revision": context.get_current_revision(),
            "schema_drift_count": len(compare_metadata(context, Base.metadata)),
            "counts": {
                table: connection.execute(
                    text(f"SELECT COUNT(*) FROM {table}")
                ).scalar_one()
                for table in (
                    "users",
                    "organizations",
                    "stores",
                    "organization_memberships",
                    "imports",
                    "orders",
                    "customers",
                )
            },
            "external_connectors_enabled": settings.EXTERNAL_CONNECTORS_ENABLED,
        }
    with TestClient(app) as client:
        evidence["health_status"] = client.get("/api/health").status_code
        evidence["ready_status"] = client.get("/api/health/ready").status_code
    print(evidence)
    expected_counts = {
        "users": 1,
        "organizations": 1,
        "stores": 1,
        "organization_memberships": 1,
        "imports": 0,
        "orders": 0,
        "customers": 0,
    }
    if not (
        evidence["dialect"] == "postgresql"
        and evidence["database"] == "bosla_fresh"
        and evidence["revision"] == "0019_my_stores"
        and evidence["schema_drift_count"] == 0
        and evidence["counts"] == expected_counts
        and evidence["external_connectors_enabled"] is False
        and evidence["health_status"] == 200
        and evidence["ready_status"] == 200
    ):
        raise SystemExit("Phase 4 final verification failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
