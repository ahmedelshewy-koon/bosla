"""SQL-side country filtering/aggregation (section 12).

``orders.country_code`` is now derived at import time and both the country
filter and the per-country breakdown run purely in SQL. These tests pin:

1. Parity with the legacy Python-side resolution (embedded below verbatim as
   the reference implementation).
2. Null / unknown-country handling for the filter and ``countries()``.
3. A query-count regression guard: a country-filtered summary must not fan out
   to the customers table nor select every distinct customer key into Python.
4. The 0004 migration backfill on a database seeded at revision 0003.
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, distinct, event, select, text
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401  (registers all tables)
from app.database.session import Base
from app.models.customer import Customer
from app.models.imports import Import
from app.models.order import Order
from app.schemas.filters import AnalyticsFilter
from app.services import analytics_service as az
from app.services.order_aggregation_service import aggregate_orders
from app.services.row_processor import CanonicalRow
from app.utils.country import country_from_phone

BACKEND_DIR = Path(__file__).resolve().parents[1]

SAUDI_1 = "966501234567"
SAUDI_2 = "966559876543"
EGYPT_1 = "201001234567"
UNKNOWN_DIGITS = "737123456"   # no calling code matches prefix 7/73/737


# --------------------------------------------------------------------------- #
# Fixtures / builders
# --------------------------------------------------------------------------- #
@pytest.fixture()
def db_env():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    statements: list[str] = []

    @event.listens_for(engine, "before_cursor_execute")
    def _capture(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    session = sessionmaker(bind=engine)()
    try:
        yield session, statements
    finally:
        session.close()
        engine.dispose()


@pytest.fixture()
def db(db_env):
    return db_env[0]


def _import(db, deleted: bool = False) -> Import:
    imp = Import(
        original_filename="t.xlsx", stored_filename="x", file_hash=f"H{deleted}",
        file_size=1, file_type="xlsx", status="COMPLETED",
        deleted_at=datetime(2026, 1, 1) if deleted else None,
    )
    db.add(imp)
    db.flush()
    return imp


def _derived_code(key: str | None) -> str | None:
    """Production derivation rule (mirrors order_aggregation_service)."""
    if key is None:
        return None
    return country_from_phone(key if key.isdigit() else None).code


_SEQ = iter(range(1, 100000))


def _order(db, imp, customer_key, *, total=100.0, status="COMPLETED") -> Order:
    o = Order(
        import_id=imp.id,
        order_number=f"O{next(_SEQ)}",
        customer_key=customer_key,
        country_code=_derived_code(customer_key),
        created_at_parsed=datetime(2026, 6, 5),
        has_valid_time=True,
        order_status_normalized=status,
        order_total=total,
        total_source="original",
        total_qty=1,
    )
    db.add(o)
    db.flush()
    return o


def _customer(db, imp, key: str) -> None:
    existing = db.execute(
        select(Customer).where(
            Customer.store_id == 1,
            Customer.customer_key == key,
        )
    ).scalar_one_or_none()
    if existing is not None:
        return
    db.add(Customer(
        import_id=imp.id, customer_key=key,
        mobile_normalized=key if key.isdigit() else None,
    ))
    db.flush()


def _seed(db) -> dict[str, set[int]]:
    """Saudi, Egyptian, unknown-digit, identity-key and no-key orders."""
    imp = _import(db)
    expected: dict[str, set[int]] = {"SA": set(), "EG": set(), "XX": set()}
    for key in (SAUDI_1, SAUDI_2, EGYPT_1, UNKNOWN_DIGITS, "id:42", "name:Ali"):
        _customer(db, imp, key)
    expected["SA"] |= {_order(db, imp, SAUDI_1).id, _order(db, imp, SAUDI_1, status="CANCELLED").id,
                       _order(db, imp, SAUDI_2).id}
    expected["EG"] |= {_order(db, imp, EGYPT_1).id}
    expected["XX"] |= {_order(db, imp, UNKNOWN_DIGITS).id, _order(db, imp, "id:42").id,
                       _order(db, imp, "name:Ali").id}
    _order(db, imp, None)  # no customer identity → NULL country, never matched
    # Orders inside a soft-deleted import must never surface.
    dead = _import(db, deleted=True)
    _customer(db, dead, SAUDI_1)
    _order(db, dead, SAUDI_1)
    return expected


# --------------------------------------------------------------------------- #
# Legacy reference implementation (the pre-change Python path, verbatim)
# --------------------------------------------------------------------------- #
def _legacy_active_import_ids(db):
    return select(Import.id).where(Import.deleted_at.is_(None))


def _legacy_key_to_mobile(db) -> dict[str, str | None]:
    rows = db.execute(
        select(Customer.customer_key, Customer.mobile_normalized)
        .where(Customer.import_id.in_(_legacy_active_import_ids(db)))
    ).all()
    out: dict[str, str | None] = {}
    for key, mobile in rows:
        if key not in out or (out[key] is None and mobile):
            out[key] = mobile
    return out


def _legacy_keys_for_country(db, country_code: str) -> list[str]:
    key_to_mobile = _legacy_key_to_mobile(db)
    order_keys = db.execute(
        select(distinct(Order.customer_key)).where(
            Order.deleted_at.is_(None),
            Order.import_id.in_(_legacy_active_import_ids(db)),
            Order.customer_key.is_not(None),
        )
    ).scalars().all()
    matched: list[str] = []
    for key in order_keys:
        mobile = key_to_mobile.get(key) or (key if key and str(key).isdigit() else None)
        if country_from_phone(mobile).code == country_code:
            matched.append(key)
    return matched


def _legacy_filtered_ids(db, country_code: str) -> set[int]:
    keys = _legacy_keys_for_country(db, country_code)
    return set(db.execute(
        select(Order.id).where(
            Order.deleted_at.is_(None),
            Order.import_id.in_(_legacy_active_import_ids(db)),
            Order.customer_key.in_(keys),
        )
    ).scalars().all())


def _sql_filtered_ids(db, country_code: str) -> set[int]:
    f = AnalyticsFilter(country_code=country_code)
    return set(db.execute(az.apply_order_filters(select(Order.id), f, db)).scalars().all())


# --------------------------------------------------------------------------- #
# 1. Parity: new SQL predicate == old Python resolution
# --------------------------------------------------------------------------- #
def test_sql_filter_matches_legacy_python_filter(db):
    expected = _seed(db)
    for code in ("SA", "EG", "XX", "AE"):
        legacy = _legacy_filtered_ids(db, code)
        assert _sql_filtered_ids(db, code) == legacy, code
    assert _legacy_filtered_ids(db, "SA") == expected["SA"]
    assert _legacy_filtered_ids(db, "XX") == expected["XX"]


def test_filter_is_case_insensitive_on_input(db):
    expected = _seed(db)
    assert _sql_filtered_ids(db, "sa") == expected["SA"]
    assert _sql_filtered_ids(db, "eg") == expected["EG"]


def test_filter_unknown_and_null_handling(db):
    _seed(db)
    # A code no customer resolves to → empty, both implementations.
    assert _sql_filtered_ids(db, "ZZ") == set() == _legacy_filtered_ids(db, "ZZ")
    # NULL-key orders (NULL country) never match any code, including "XX".
    null_key_ids = set(db.execute(
        select(Order.id).where(Order.customer_key.is_(None))
    ).scalars().all())
    assert null_key_ids
    for code in ("SA", "EG", "XX"):
        assert not (null_key_ids & _sql_filtered_ids(db, code))


def test_pipeline_derives_country_code_on_aggregated_orders():
    def row(i, **kw):
        cr = CanonicalRow(index=i, excel_row_number=i + 2, sheet_name="S", raw_data={})
        cr.order_number = f"N{i}"
        for k, v in kw.items():
            setattr(cr, k, v)
        return cr

    rows = [
        row(0, customer_key=SAUDI_1, mobile_normalized=SAUDI_1),
        row(1, customer_key=EGYPT_1, mobile_normalized=EGYPT_1),
        row(2, customer_key=UNKNOWN_DIGITS, mobile_normalized=UNKNOWN_DIGITS),
        row(3, customer_key="id:42"),
        row(4, customer_key=None),
    ]
    orders, _ = aggregate_orders(rows)
    by_number = {o.order_number: o.country_code for o in orders}
    assert by_number == {"N0": "SA", "N1": "EG", "N2": "XX", "N3": "XX", "N4": None}


# --------------------------------------------------------------------------- #
# 2. countries() aggregation
# --------------------------------------------------------------------------- #
def test_countries_buckets_and_labels(db):
    _seed(db)
    result = az.countries(db, AnalyticsFilter())
    by_code = {r["country_code"]: r for r in result}
    assert set(by_code) == {"SA", "EG", "XX"}

    sa = by_code["SA"]
    assert sa["customers"] == 2            # two distinct Saudi keys
    assert sa["distinct_orders"] == 3
    assert sa["completed_orders"] == 2     # one Saudi order is CANCELLED
    assert sa["country_en"] == "Saudi Arabia"
    assert sa["country_ar"] == "السعودية"
    assert sa["dial_code"] == "966"
    assert sa["flag"] == "🇸🇦"

    xx = by_code["XX"]
    assert xx["customers"] == 3            # unknown digits + id: + name: keys
    assert xx["country_en"] == "Unknown"
    assert xx["dial_code"] == ""

    # Response contract: every field the frontend consumes is present.
    for row in result:
        assert {
            "country_code", "country_ar", "country_en", "dial_code", "flag",
            "customers", "distinct_orders", "completed_orders", "total_sales",
            "total_profit", "quantity", "average_order_value", "profit_margin",
            "sales_share",
        } <= set(row)
    # Sorted by sales, shares sum to 100 for non-empty data.
    sales = [r["total_sales"] for r in result]
    assert sales == sorted(sales, reverse=True)
    assert round(sum(r["sales_share"] for r in result), 1) == 100.0


def test_countries_excludes_null_keys_and_deleted_imports(db):
    imp = _import(db)
    _order(db, imp, None)                        # keyed to nobody → excluded
    dead = _import(db, deleted=True)
    _order(db, dead, SAUDI_1)                    # deleted import → excluded
    assert az.countries(db, AnalyticsFilter()) == []


def test_countries_on_empty_database(db):
    assert az.countries(db, AnalyticsFilter()) == []


def test_countries_folds_legacy_null_country_into_unknown_bucket(db):
    imp = _import(db)
    o = _order(db, imp, "id:7")
    o.country_code = None                        # pre-backfill legacy row
    db.flush()
    result = az.countries(db, AnalyticsFilter())
    assert [r["country_code"] for r in result] == ["XX"]
    assert result[0]["customers"] == 1


# --------------------------------------------------------------------------- #
# 3. Query-count regression: country-filtered summary stays in SQL
# --------------------------------------------------------------------------- #
def test_country_filtered_summary_query_shape(db_env):
    db, statements = db_env
    _seed(db)
    f = AnalyticsFilter(country_code="SA")

    statements.clear()
    result = az.summary(db, f)
    assert result["distinct_orders"] == 3

    # Bounded number of statements (legacy issued extra per-filter fan-out
    # queries: customers scan + distinct-order-keys scan for EVERY filtered
    # statement built).
    assert len(statements) < 8, statements

    lowered = [s.lower() for s in statements]
    # Never resolves countries via the customers table any more.
    assert not any("from customers" in s for s in lowered), statements
    # Never selects all distinct customer keys into Python without a country
    # predicate (the legacy _keys_for_country shape).
    for s in lowered:
        if s.lstrip().startswith("select distinct orders.customer_key"):
            assert "country_code" in s, s


# --------------------------------------------------------------------------- #
# 4. Migration 0004 backfill
# --------------------------------------------------------------------------- #
def _alembic_config(db_url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


def test_backfill_populates_country_code(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'backfill.db'}"
    from app.core.config import settings

    monkeypatch.setattr(settings, "DATABASE_URL", url)
    cfg = _alembic_config(url)
    command.upgrade(cfg, "0003_refresh_sessions")

    engine = create_engine(url)
    with engine.begin() as conn:
        conn.execute(text(
            "INSERT INTO imports (original_filename, stored_filename, file_hash, "
            "file_size, file_type, row_count, valid_row_count, issue_count, "
            "order_count, total_sales, status, progress) "
            "VALUES ('f', 's', 'h', 1, 'xlsx', 0, 0, 0, 0, 0, 'COMPLETED', 0)"
        ))
        imp_id = conn.execute(text("SELECT id FROM imports")).scalar()
        for key in (SAUDI_1, EGYPT_1, "id:42"):
            conn.execute(text(
                "INSERT INTO customers (import_id, customer_key, mobile_normalized) "
                "VALUES (:i, :k, :m)"
            ), {"i": imp_id, "k": key, "m": key if key.isdigit() else None})
        for n, key in enumerate([SAUDI_1, SAUDI_1, EGYPT_1, "id:42", None]):
            conn.execute(text(
                "INSERT INTO orders (import_id, order_number, customer_key, "
                "has_valid_time, order_status_normalized, total_source, "
                "cost_source, profit_source, item_count) "
                "VALUES (:i, :n, :k, 0, 'COMPLETED', 'original', 'missing', 'missing', 0)"
            ), {"i": imp_id, "n": f"B{n}", "k": key})
    engine.dispose()

    command.upgrade(cfg, "head")

    engine = create_engine(url)
    with engine.connect() as conn:
        rows = conn.execute(
            text("SELECT order_number, country_code FROM orders ORDER BY order_number")
        ).all()
    engine.dispose()

    assert dict(rows) == {"B0": "SA", "B1": "SA", "B2": "EG", "B3": "XX", "B4": None}


def test_upgrade_head_on_empty_database_includes_0004(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'empty.db'}"
    from app.core.config import settings

    monkeypatch.setattr(settings, "DATABASE_URL", url)
    command.upgrade(_alembic_config(url), "head")

    engine = create_engine(url)
    with engine.connect() as conn:
        cols = {r[1] for r in conn.execute(text("PRAGMA table_info(orders)"))}
    engine.dispose()
    assert "country_code" in cols
