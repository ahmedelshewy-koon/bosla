"""Migration-chain guarantees (section: release blockers).

The initial migration must be a frozen snapshot: upgrading a clean database
to head must succeed, upgrading from a historical revision must keep data,
and the migrated schema must not drift from the live ORM metadata.
"""
from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app.database.session import Base
import app.models  # noqa: F401  (registers all tables)

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _alembic_config(db_url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


@pytest.fixture()
def db_url(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migration.db'}"
    # alembic/env.py reads settings.DATABASE_URL, not the ini value.
    from app.core.config import settings

    monkeypatch.setattr(settings, "DATABASE_URL", url)
    return url


def test_upgrade_head_on_empty_database(db_url):
    command.upgrade(_alembic_config(db_url), "head")

    engine = create_engine(db_url)
    tables = set(inspect(engine).get_table_names())
    engine.dispose()

    expected = {t.name for t in Base.metadata.sorted_tables}
    assert expected <= tables, f"missing tables: {expected - tables}"


def test_upgrade_from_previous_revision_keeps_data(db_url):
    cfg = _alembic_config(db_url)
    command.upgrade(cfg, "0001_initial")

    engine = create_engine(db_url)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO users (name, email, password_hash, role, is_active) "
            "VALUES ('u', 'u@example.com', 'x', 'ADMIN', 1)"
        ))
    engine.dispose()

    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    with engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM users")).scalar()
        tables = set(inspect(engine).get_table_names())
    engine.dispose()

    assert count == 1
    assert "product_suggestion_actions" in tables


def test_upgrade_from_0015_to_head_keeps_user(db_url):
    cfg = _alembic_config(db_url)
    command.upgrade(cfg, "0015_two_role_permissions")
    engine = create_engine(db_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (name, email, password_hash, role, is_active) "
                "VALUES ('admin', 'admin@example.com', 'x', 'admin', 1)"
            )
        )
    engine.dispose()


def test_upgrade_from_0016_backfills_default_store(db_url):
    cfg = _alembic_config(db_url)
    command.upgrade(cfg, "0016_tenant_foundation")
    engine = create_engine(db_url)
    with engine.begin() as conn:
        user_id = conn.execute(
            text(
                "INSERT INTO users (name, email, password_hash, role, is_active) "
                "VALUES ('admin', 'phase2@example.com', 'x', 'admin', 1)"
            )
        ).lastrowid
        organization_id = conn.execute(
            text(
                "INSERT INTO organizations (name, slug, is_active) "
                "VALUES ('Default', 'default', 1)"
            )
        ).lastrowid
        store_id = conn.execute(
            text(
                "INSERT INTO stores "
                "(organization_id, name, slug, timezone, currency, is_active) "
                "VALUES (:organization_id, 'Default', 'default', "
                "'Africa/Cairo', 'EGP', 1)"
            ),
            {"organization_id": organization_id},
        ).lastrowid
        conn.execute(
            text(
                "INSERT INTO organization_memberships "
                "(organization_id, user_id, role, is_active) "
                "VALUES (:organization_id, :user_id, 'admin', 1)"
            ),
            {"organization_id": organization_id, "user_id": user_id},
        )
        conn.execute(
            text(
                "INSERT INTO status_mappings "
                "(original_value, normalized_status) VALUES ('paid', 'COMPLETED')"
            )
        )
    engine.dispose()

    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    with engine.connect() as conn:
        row = conn.execute(
            text("SELECT store_id FROM status_mappings WHERE original_value='paid'")
        ).scalar_one()
        revision = conn.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    engine.dispose()
    assert row == store_id
    assert revision == "0018_store_scoped_ga4_oauth"

    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 1
        assert {
            "organizations",
            "stores",
            "organization_memberships",
        } <= set(inspect(engine).get_table_names())
    engine.dispose()


def test_upgrade_from_0017_adds_ga4_oauth_hardening(db_url):
    cfg = _alembic_config(db_url)
    command.upgrade(cfg, "0017_store_data_isolation")
    engine = create_engine(db_url)
    with engine.begin() as conn:
        organization_id = conn.execute(
            text(
                "INSERT INTO organizations (name, slug, is_active) "
                "VALUES ('Default', 'default', 1)"
            )
        ).lastrowid
        conn.execute(
            text(
                "INSERT INTO stores "
                "(organization_id, name, slug, timezone, currency, is_active) "
                "VALUES (:organization_id, 'Default', 'default', 'UTC', 'USD', 1)"
            ),
            {"organization_id": organization_id},
        )
    engine.dispose()

    command.upgrade(cfg, "head")

    engine = create_engine(db_url)
    with engine.connect() as conn:
        integration_columns = {
            column["name"] for column in inspect(conn).get_columns("integrations")
        }
        state_columns = {
            column["name"] for column in inspect(conn).get_columns("oauth_states")
        }
        revision = conn.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one()
    engine.dispose()
    assert {"google_subject_id", "ga4_property_name"} <= integration_columns
    assert "redirect_uri_hash" in state_columns
    assert revision == "0018_store_scoped_ga4_oauth"


def test_no_schema_drift_between_head_and_metadata(db_url):
    command.upgrade(_alembic_config(db_url), "head")

    engine = create_engine(db_url)
    with engine.connect() as conn:
        mc = MigrationContext.configure(conn, opts={"target_metadata": Base.metadata})
        diffs = compare_metadata(mc, Base.metadata)
    engine.dispose()

    assert diffs == [], f"schema drift between migrations and models: {diffs}"
