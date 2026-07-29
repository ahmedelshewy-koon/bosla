"""Fail closed before any Phase 1 database task.

The expected database name is supplied by the task environment so this helper
does not impose a production database-name policy.
"""

from __future__ import annotations

import os

from sqlalchemy import text

from app.database.session import engine


def main() -> int:
    expected_database = os.environ.get("PHASE1_EXPECTED_DATABASE")
    if not expected_database:
        raise SystemExit("PHASE1_EXPECTED_DATABASE is required")
    with engine.connect() as connection:
        dialect = connection.dialect.name
        database = (
            connection.execute(text("SELECT current_database()")).scalar_one()
            if dialect == "postgresql"
            else "<non-postgresql>"
        )
    if dialect != "postgresql" or database != expected_database:
        raise SystemExit(
            f"Phase 1 database guard failed: dialect={dialect}, database={database}"
        )
    print(f"Phase 1 database guard passed: dialect={dialect}, database={database}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
