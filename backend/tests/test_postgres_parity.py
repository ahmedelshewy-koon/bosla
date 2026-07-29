"""PostgreSQL 16+ parity (Track C).

Gated on ``BOSLA_PG_URL`` (a SQLAlchemy URL to a disposable PostgreSQL
database). Skipped when unset so the default SQLite run stays fast; CI sets it
to a PostgreSQL 16 service. These tests prove the things SQLite cannot vouch
for: real migration chain, JSONB, ``date_trunc`` grouping, advisory-lock
concurrency, and schema/metadata agreement on Postgres.

Run locally, e.g.:
    BOSLA_PG_URL=postgresql+psycopg://postgres:x@127.0.0.1:5566/bosla_test \
        pytest tests/test_postgres_parity.py
"""

from __future__ import annotations

import os
import threading
from datetime import datetime

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.database.session import Base
from pathlib import Path

PG_URL = os.getenv("BOSLA_PG_URL")

pytestmark = pytest.mark.skipif(not PG_URL, reason="BOSLA_PG_URL not set (PostgreSQL parity)")

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _drop_everything(engine) -> None:
    with engine.begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE"))
        conn.execute(text("CREATE SCHEMA public"))


def _alembic_cfg(url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", url)
    return cfg


@pytest.fixture()
def engine(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "DATABASE_URL", PG_URL)
    eng = create_engine(PG_URL)
    _drop_everything(eng)
    yield eng
    eng.dispose()


# --------------------------------------------------------------------------- #
# Migrations (acceptance 14–16)
# --------------------------------------------------------------------------- #
def test_fresh_migration_to_head(engine):
    command.upgrade(_alembic_cfg(PG_URL), "head")
    tables = set(inspect(engine).get_table_names())
    expected = {t.name for t in Base.metadata.sorted_tables}
    assert expected <= tables


def test_store_isolation_upgrade_from_0016(engine):
    cfg = _alembic_cfg(PG_URL)
    command.upgrade(cfg, "0016_tenant_foundation")
    with engine.begin() as conn:
        organization_id = conn.execute(
            text(
                "INSERT INTO organizations (name, slug, is_active) "
                "VALUES ('Default', 'default', true) RETURNING id"
            )
        ).scalar_one()
        store_id = conn.execute(
            text(
                "INSERT INTO stores "
                "(organization_id, name, slug, timezone, currency, is_active) "
                "VALUES (:organization_id, 'Default', 'default', "
                "'Africa/Cairo', 'EGP', true) RETURNING id"
            ),
            {"organization_id": organization_id},
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO status_mappings "
                "(original_value, normalized_status) VALUES ('paid', 'COMPLETED')"
            )
        )

    command.upgrade(cfg, "head")

    with engine.connect() as conn:
        assert conn.execute(
            text(
                "SELECT store_id FROM status_mappings "
                "WHERE original_value = 'paid'"
            )
        ).scalar_one() == store_id
        assert conn.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one() == "0018_store_scoped_ga4_oauth"


def test_ga4_oauth_upgrade_from_0017(engine):
    cfg = _alembic_cfg(PG_URL)
    command.upgrade(cfg, "0017_store_data_isolation")
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        integration_columns = {
            column["name"] for column in inspect(conn).get_columns("integrations")
        }
        state_columns = {
            column["name"] for column in inspect(conn).get_columns("oauth_states")
        }
        assert {"google_subject_id", "ga4_property_name"} <= integration_columns
        assert "redirect_uri_hash" in state_columns
        assert conn.execute(
            text("SELECT version_num FROM alembic_version")
        ).scalar_one() == "0018_store_scoped_ga4_oauth"


def test_upgrade_from_0001_preserves_data(engine):
    cfg = _alembic_cfg(PG_URL)
    command.upgrade(cfg, "0001_initial")
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO users (name, email, password_hash, role, is_active) "
            "VALUES ('u', 'pg@example.com', 'x', 'admin', true)"
        ))
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        count = conn.execute(text("SELECT COUNT(*) FROM users")).scalar()
        tables = set(inspect(engine).get_table_names())
    assert count == 1
    assert {"refresh_sessions", "jobs", "product_suggestion_actions"} <= tables
    # orders.country_code exists after 0004.
    cols = {c["name"] for c in inspect(engine).get_columns("orders")}
    assert "country_code" in cols


def test_tenant_foundation_upgrade_from_0015_and_constraints(engine):
    cfg = _alembic_cfg(PG_URL)
    command.upgrade(cfg, "0015_two_role_permissions")
    with engine.begin() as conn:
        user_id = conn.execute(
            text(
                "INSERT INTO users (name, email, password_hash, role, is_active) "
                "VALUES ('admin', 'tenant-pg@example.com', 'x', 'admin', true) "
                "RETURNING id"
            )
        ).scalar_one()
    command.upgrade(cfg, "head")
    with engine.begin() as conn:
        organization_id = conn.execute(
            text(
                "INSERT INTO organizations "
                "(name, slug, is_active) VALUES ('Org', 'org', true) RETURNING id"
            )
        ).scalar_one()
        conn.execute(
            text(
                "INSERT INTO stores "
                "(organization_id, name, slug, timezone, currency, is_active) "
                "VALUES (:organization_id, 'Store', 'main', 'Africa/Cairo', 'EGP', true)"
            ),
            {"organization_id": organization_id},
        )
        conn.execute(
            text(
                "INSERT INTO organization_memberships "
                "(organization_id, user_id, role, is_active) "
                "VALUES (:organization_id, :user_id, 'admin', true)"
            ),
            {"organization_id": organization_id, "user_id": user_id},
        )
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 1
        assert conn.execute(
            text("SELECT COUNT(*) FROM organizations")
        ).scalar_one() == 1
        assert conn.execute(text("SELECT COUNT(*) FROM stores")).scalar_one() == 1
        assert conn.execute(
            text("SELECT COUNT(*) FROM organization_memberships")
        ).scalar_one() == 1
    command.downgrade(cfg, "0015_two_role_permissions")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM users")).scalar_one() == 1
        assert "organizations" not in inspect(conn).get_table_names()
    command.upgrade(cfg, "head")


def test_no_schema_drift_on_postgres(engine):
    command.upgrade(_alembic_cfg(PG_URL), "head")
    with engine.connect() as conn:
        mc = MigrationContext.configure(conn, opts={"target_metadata": Base.metadata})
        diffs = compare_metadata(mc, Base.metadata)
    assert diffs == [], f"schema drift on PostgreSQL: {diffs}"


def test_single_alembic_head():
    from alembic.script import ScriptDirectory

    script = ScriptDirectory.from_config(_alembic_cfg(PG_URL))
    assert len(script.get_heads()) == 1, script.get_heads()


# --------------------------------------------------------------------------- #
# Runtime parity: JSONB, date_trunc, lifecycle, concurrency (17, 22)
# --------------------------------------------------------------------------- #
@pytest.fixture()
def pg_session(engine):
    # Build schema straight from metadata for the runtime tests.
    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        organization_id = connection.execute(
            text(
                "INSERT INTO organizations (name, slug, is_active) "
                "VALUES ('Test', 'test', true) RETURNING id"
            )
        ).scalar_one()
        connection.execute(
            text(
                "INSERT INTO stores "
                "(organization_id, name, slug, timezone, currency, is_active) "
                "VALUES (:organization_id, 'Default', 'default', "
                "'Africa/Cairo', 'EGP', true)"
            ),
            {"organization_id": organization_id},
        )
    Session = sessionmaker(bind=engine)
    yield Session
    engine.dispose()


def _seed_orders(db):
    from app.models.imports import Import
    from app.models.order import Order

    imp = Import(original_filename="t.xlsx", stored_filename="x", file_hash="H",
                 file_size=1, file_type="xlsx", status="COMPLETED")
    db.add(imp)
    db.flush()
    rows = [
        ("966500000001", datetime(2026, 5, 10), 80.0),
        ("966500000001", datetime(2026, 6, 12), 120.0),
        ("966500000002", datetime(2026, 5, 20), 300.0),
        ("966500000003", datetime(2026, 6, 5), 100.0),
    ]
    for i, (key, dt, total) in enumerate(rows):
        db.add(Order(import_id=imp.id, order_number=f"O{i}", customer_key=key,
                     created_at_parsed=dt, has_valid_time=True,
                     order_status_normalized="COMPLETED", order_total=total,
                     total_source="original", country_code="SA"))
    db.commit()
    return imp.id


def test_jsonb_roundtrip(pg_session):
    from app.models.imports import Import
    from app.models.source_row import SourceRow

    with pg_session() as db:
        imp = Import(original_filename="t.xlsx", stored_filename="x", file_hash="H",
                     file_size=1, file_type="xlsx", status="COMPLETED")
        db.add(imp)
        db.flush()
        db.add(SourceRow(import_id=imp.id, excel_row_number=2,
                         raw_data={"العميل": "أحمد", "total": 100, "nested": {"a": [1, 2]}}))
        db.commit()
        row = db.query(SourceRow).one()
        assert row.raw_data["العميل"] == "أحمد"
        assert row.raw_data["nested"]["a"] == [1, 2]
        # Confirm the column is真JSONB (not plain text) on PostgreSQL.
        col = inspect(db.bind).get_columns("source_rows")
        raw = next(c for c in col if c["name"] == "raw_data")
        assert "JSONB" in str(raw["type"]).upper()


def test_lifecycle_summary_on_postgres(pg_session):
    from app.schemas.lifecycle import LifecycleFilter
    from app.services import lifecycle_service as svc

    with pg_session() as db:
        _seed_orders(db)
        june = LifecycleFilter(date_from=datetime(2026, 6, 1),
                               date_to=datetime(2026, 6, 30, 23, 59, 59))
        s = svc.summary(db, june)
        assert s["segments"]["retained"]["count"] == 1   # ...001 (May+June)
        assert s["segments"]["lost"]["count"] == 1        # ...002 (May only)
        assert s["segments"]["new"]["count"] == 1         # ...003 (June only)
        assert s["totals"]["retention_rate"] == 50.0
        # date_trunc-based monthly trends must bucket correctly on PG.
        t = svc.trends(db, LifecycleFilter(date_from=datetime(2026, 5, 1),
                                           date_to=datetime(2026, 6, 30, 23, 59, 59)), "month")
        buckets = {b["bucket"][:7] for b in t["buckets"]}
        assert "2026-05" in buckets and "2026-06" in buckets


def test_country_filter_in_sql_on_postgres(pg_session):
    from app.schemas.filters import AnalyticsFilter
    from app.services import analytics_service as az

    with pg_session() as db:
        _seed_orders(db)
        f = AnalyticsFilter(country_code="SA")
        summary = az.summary(db, f)
        assert summary["distinct_orders"] == 4
        # A non-matching country yields nothing.
        assert az.summary(db, AnalyticsFilter(country_code="EG"))["distinct_orders"] == 0


def test_concurrent_confirm_advisory_lock_on_postgres(pg_session):
    """Two threads confirm the same import; the advisory lock + atomic claim
    guarantee exactly one winner on real PostgreSQL."""
    from app.core.constants import ImportStatus
    from app.core.exceptions import DuplicateImportError
    from app.models.imports import Import
    from app.services import import_service as isvc

    with pg_session() as db:
        imp = Import(original_filename="t.csv", stored_filename="missing.csv",
                     file_hash="RACE", file_size=1, file_type="csv",
                     status=ImportStatus.VALIDATED.value)
        db.add(imp)
        db.commit()
        import_id = imp.id

    outcomes: list[str] = []
    lock = threading.Lock()

    def attempt():
        with pg_session() as db:
            try:
                isvc.confirm_import(db, import_id, None, user_id=None)
                r = "won"
            except DuplicateImportError:
                r = "conflict"
            except Exception:
                r = "won_then_failed"  # passed the guard, file missing
        with lock:
            outcomes.append(r)

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert outcomes.count("conflict") == 1, outcomes
    assert sum(1 for o in outcomes if o != "conflict") == 1, outcomes
