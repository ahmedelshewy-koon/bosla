"""Portable column types.

``JSONType`` uses PostgreSQL ``JSONB`` in production and the generic SQLAlchemy
``JSON`` on other backends (e.g. SQLite for local demos). This keeps the schema
identical in intent while letting the app run without a Postgres server.
"""

from __future__ import annotations

from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

# Default JSON, upgraded to JSONB on PostgreSQL.
JSONType = JSON().with_variant(JSONB(), "postgresql")
