"""Emit Phase 3 acceptance evidence without credentials."""

from __future__ import annotations

from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

import app.models  # noqa: F401
from app.core.config import settings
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
                "integrations",
                "oauth_states",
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
        integration_columns = {
            column["name"] for column in inspector.get_columns("integrations")
        }
        oauth_state_columns = {
            column["name"] for column in inspector.get_columns("oauth_states")
        }

    with TestClient(app) as client:
        health_status = client.get("/api/health").status_code
        ready_status = client.get("/api/health/ready").status_code

    oauth_configuration = {
        "client_id_configured": bool(settings.GOOGLE_OAUTH_CLIENT_ID),
        "client_secret_configured": bool(settings.GOOGLE_OAUTH_CLIENT_SECRET),
        "dedicated_encryption_key_configured": bool(
            settings.GA4_TOKEN_ENCRYPTION_KEY
            and settings.GA4_TOKEN_ENCRYPTION_KEY != settings.SECRET_KEY
        ),
    }
    evidence = {
        "dialect": dialect,
        "database": database,
        "revision": revision,
        "schema_drift_count": len(drift),
        "counts": counts,
        "user_role_status_counts": user_states,
        "membership_role_status_counts": membership_states,
        "ga4_schema_columns_present": {
            "google_subject_id": "google_subject_id" in integration_columns,
            "ga4_property_name": "ga4_property_name" in integration_columns,
            "redirect_uri_hash": "redirect_uri_hash" in oauth_state_columns,
        },
        "oauth_configuration": oauth_configuration,
        "health_status": health_status,
        "ready_status": ready_status,
    }
    print(evidence)
    passed = (
        dialect == "postgresql"
        and database == "bosla_fresh"
        and revision == "0018_store_scoped_ga4_oauth"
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
            "integrations": 0,
            "oauth_states": 0,
        }
        and user_states == [("admin", True, 1)]
        and membership_states == [("admin", True, 1)]
        and {"google_subject_id", "ga4_property_name"} <= integration_columns
        and "redirect_uri_hash" in oauth_state_columns
        and health_status == 200
        and ready_status == 200
    )
    if not passed:
        raise SystemExit("Phase 3 final verification failed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
