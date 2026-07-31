"""Site Analytics: not-connected/no-property guards, report shaping, the
comparison-period date-range payload, and GA4↔Bosla reconciliation logic.

All Google HTTP calls are monkeypatched on ``app.services.google_oauth_client``
— no real network traffic. Report-shaping tests call ``site_analytics_service``
directly (fast, precise); a couple of guard/RBAC tests go through the full
HTTP stack to prove the endpoints wire the same guards in.
"""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core import encryption
from app.core.config import settings
from app.core.exceptions import ValidationAppError
from app.core.security import hash_password
from app.core.store_scope import store_scope
from app.database.session import Base, get_db
from app.main import app
from app.models.imports import Import
from app.models.integration import Integration
from app.models.order import Order
from app.models.user import User
from app.schemas.ga4 import SiteAnalyticsFilter
from app.services import ga4_service, site_analytics_service as svc

PASSWORD = "Passw0rd!"
FAKE_TOKEN = "fake-refresh-token"  # noqa: S105
PROPERTY_ID = "987654321"


# --------------------------------------------------------------------------- #
# Service-level fixtures (direct sqlite session, no HTTP)
# --------------------------------------------------------------------------- #
@pytest.fixture()
def db():
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    try:
        yield session
    finally:
        session.close()
    ga4_service._token_cache.clear()
    svc.clear_report_cache()


def _connected_row(db) -> Integration:
    svc.clear_report_cache()
    row = Integration(
        provider="ga4", display_name="Google Analytics 4",
        encrypted_refresh_token=encryption.encrypt(FAKE_TOKEN),
        google_account_email="owner@ish7an.example",
        ga4_account_id="123456", ga4_property_id=PROPERTY_ID,
        site_domain="ish7an.kounworld.com", status="connected", enabled=True,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    # Pre-seed a valid cached access token so report calls skip the refresh
    # round trip entirely (that path is covered by test_ga4_oauth.py).
    ga4_service._token_cache[row.id] = ("fake-access-token", datetime(2999, 1, 1, tzinfo=timezone.utc))
    return row


def _order(db, imp, order_number, total, when):
    o = Order(
        import_id=imp.id, order_number=order_number, order_total=total,
        created_at_parsed=when, has_valid_time=True,
        order_status_normalized="COMPLETED", total_source="original",
    )
    db.add(o)
    return o


def _import(db) -> Import:
    imp = Import(
        original_filename="t.xlsx", stored_filename="x", file_hash="H",
        file_size=1, file_type="xlsx", status="COMPLETED",
    )
    db.add(imp)
    db.flush()
    return imp


def make_run_report_stub(responses_by_dimensions: dict[tuple[str, ...], dict], captured: list | None = None):
    def _stub(access_token, property_id, body):
        if captured is not None:
            captured.append(body)
        dims = tuple(d["name"] for d in body.get("dimensions", []))
        return responses_by_dimensions[dims]
    return _stub


F_NO_COMPARE = SiteAnalyticsFilter(date_from=date(2026, 7, 1), date_to=date(2026, 7, 10), compare=False)
F_COMPARE = SiteAnalyticsFilter(date_from=date(2026, 7, 1), date_to=date(2026, 7, 10), compare=True)


# --------------------------------------------------------------------------- #
# Guards
# --------------------------------------------------------------------------- #
def test_overview_raises_not_connected_when_no_integration_row(db):
    with pytest.raises(ValidationAppError) as exc:
        svc.overview(db, F_NO_COMPARE)
    assert exc.value.code == "GA4_NOT_CONNECTED"


def test_overview_raises_property_not_selected(db):
    db.add(Integration(
        provider="ga4", display_name="Google Analytics 4",
        encrypted_refresh_token=encryption.encrypt(FAKE_TOKEN),
        status="needs_property_selection", enabled=True,
    ))
    db.commit()
    with pytest.raises(ValidationAppError) as exc:
        svc.overview(db, F_NO_COMPARE)
    assert exc.value.code == "GA4_PROPERTY_NOT_SELECTED"


# --------------------------------------------------------------------------- #
# Date-range / comparison-period payload assembly
# --------------------------------------------------------------------------- #
def test_compare_period_matches_previous_period_convention(db, monkeypatch):
    _connected_row(db)
    captured: list = []
    stub = make_run_report_stub(
        {("dateRange",): {"metricHeaders": [{"name": "activeUsers"}, {"name": "newUsers"},
                                            {"name": "sessions"}, {"name": "engagementRate"},
                                            {"name": "screenPageViews"}], "rows": []}},
        captured,
    )
    monkeypatch.setattr("app.services.site_analytics_service.google_oauth_client.run_report", stub)

    svc.overview(db, F_COMPARE)

    assert len(captured) == 1
    date_ranges = captured[0]["dateRanges"]
    assert date_ranges == [
        {"startDate": "2026-07-01", "endDate": "2026-07-10", "name": "current"},
        # span is 9 days; previous period is the 9 days immediately preceding.
        {"startDate": "2026-06-21", "endDate": "2026-06-30", "name": "previous"},
    ]
    assert captured[0]["dimensions"] == [{"name": "dateRange"}]


def test_no_compare_sends_single_date_range(db, monkeypatch):
    _connected_row(db)
    captured: list = []
    stub = make_run_report_stub(
        {("dateRange",): {"metricHeaders": [{"name": "activeUsers"}, {"name": "newUsers"},
                                            {"name": "sessions"}, {"name": "engagementRate"},
                                            {"name": "screenPageViews"}], "rows": []}},
        captured,
    )
    monkeypatch.setattr("app.services.site_analytics_service.google_oauth_client.run_report", stub)

    svc.overview(db, F_NO_COMPARE)
    assert len(captured[0]["dateRanges"]) == 1


# --------------------------------------------------------------------------- #
# Overview shaping
# --------------------------------------------------------------------------- #
def test_overview_shapes_growth_when_comparing(db, monkeypatch):
    _connected_row(db)
    response = {
        "metricHeaders": [{"name": "activeUsers"}, {"name": "newUsers"}, {"name": "sessions"},
                           {"name": "engagementRate"}, {"name": "screenPageViews"}],
        "rows": [
            {"dimensionValues": [{"value": "current"}],
             "metricValues": [{"value": "120"}, {"value": "40"}, {"value": "150"}, {"value": "0.65"}, {"value": "500"}]},
            {"dimensionValues": [{"value": "previous"}],
             "metricValues": [{"value": "100"}, {"value": "30"}, {"value": "120"}, {"value": "0.60"}, {"value": "400"}]},
        ],
    }
    monkeypatch.setattr(
        "app.services.site_analytics_service.google_oauth_client.run_report",
        lambda access_token, property_id, body: response,
    )

    out = svc.overview(db, F_COMPARE)
    assert out.users.current == 120
    assert out.users.previous == 100
    assert out.users.growth_pct == 20.0
    assert out.new_users.growth_pct == pytest.approx(33.33, abs=0.01)


def test_overview_has_no_previous_without_compare(db, monkeypatch):
    _connected_row(db)
    response = {
        "metricHeaders": [{"name": "activeUsers"}, {"name": "newUsers"}, {"name": "sessions"},
                           {"name": "engagementRate"}, {"name": "screenPageViews"}],
        "rows": [{"dimensionValues": [{"value": "current"}],
                  "metricValues": [{"value": "10"}, {"value": "5"}, {"value": "12"}, {"value": "0.5"}, {"value": "30"}]}],
    }
    monkeypatch.setattr(
        "app.services.site_analytics_service.google_oauth_client.run_report",
        lambda access_token, property_id, body: response,
    )

    out = svc.overview(db, F_NO_COMPARE)
    assert out.users.current == 10
    assert out.users.previous is None
    assert out.users.growth_pct is None


# --------------------------------------------------------------------------- #
# Realtime
# --------------------------------------------------------------------------- #
def test_realtime_active_users(db, monkeypatch):
    _connected_row(db)
    monkeypatch.setattr(
        "app.services.site_analytics_service.google_oauth_client.run_realtime_report",
        lambda access_token, property_id, body: {"rows": [{"metricValues": [{"value": "7"}]}]},
    )
    assert svc.realtime(db).active_users == 7


def test_realtime_zero_when_no_rows(db, monkeypatch):
    _connected_row(db)
    monkeypatch.setattr(
        "app.services.site_analytics_service.google_oauth_client.run_realtime_report",
        lambda access_token, property_id, body: {"rows": []},
    )
    assert svc.realtime(db).active_users == 0


def test_report_cache_is_scoped_by_store_property_and_date(db, monkeypatch):
    row_a = _connected_row(db)
    row_b = Integration(
        store_id=2,
        provider="ga4",
        display_name="Google Analytics 4",
        encrypted_refresh_token=encryption.encrypt(FAKE_TOKEN),
        ga4_property_id="222222222",
        status="connected",
        enabled=True,
    )
    db.add(row_b)
    db.commit()
    db.refresh(row_b)
    ga4_service._token_cache[row_b.id] = (
        "fake-access-token-b",
        datetime(2999, 1, 1, tzinfo=timezone.utc),
    )
    calls: list[str] = []

    def run_report(_access_token, property_id, _body):
        calls.append(property_id)
        return {"rows": []}

    monkeypatch.setattr(
        "app.services.site_analytics_service.google_oauth_client.run_report",
        run_report,
    )
    body_a = {"dateRanges": [{"startDate": "2026-07-01", "endDate": "2026-07-07"}]}
    body_b = {"dateRanges": [{"startDate": "2026-07-08", "endDate": "2026-07-14"}]}

    svc._cached_report(db, row_a, body_a)
    svc._cached_report(db, row_a, body_a)
    svc._cached_report(db, row_b, body_a)
    svc._cached_report(db, row_a, body_b)

    assert calls == [PROPERTY_ID, "222222222", PROPERTY_ID]


# --------------------------------------------------------------------------- #
# Ecommerce funnel
# --------------------------------------------------------------------------- #
def test_ecommerce_funnel_computes_counts_and_drop_off(db, monkeypatch):
    _connected_row(db)
    response = {
        "rows": [
            {"dimensionValues": [{"value": "session_start"}], "metricValues": [{"value": "1000"}]},
            {"dimensionValues": [{"value": "view_item"}], "metricValues": [{"value": "400"}]},
            {"dimensionValues": [{"value": "add_to_cart"}], "metricValues": [{"value": "150"}]},
            {"dimensionValues": [{"value": "begin_checkout"}], "metricValues": [{"value": "80"}]},
            {"dimensionValues": [{"value": "purchase"}], "metricValues": [{"value": "50"}]},
        ]
    }
    monkeypatch.setattr(
        "app.services.site_analytics_service.google_oauth_client.run_report",
        lambda access_token, property_id, body: response,
    )

    steps = svc.ecommerce_funnel(db, F_NO_COMPARE)
    counts = {s.event_name: s.count for s in steps}
    assert counts == {
        "session_start": 1000, "view_item": 400, "add_to_cart": 150,
        "begin_checkout": 80, "purchase": 50,
    }
    view_item_step = next(s for s in steps if s.event_name == "view_item")
    assert view_item_step.drop_off_pct == 60.0  # 1 - 400/1000


# --------------------------------------------------------------------------- #
# Reconciliation
# --------------------------------------------------------------------------- #
def test_reconciliation_buckets_matched_missing_and_conversion(db, monkeypatch):
    _connected_row(db)
    imp = _import(db)
    _order(db, imp, "A1", 100.0, datetime(2026, 7, 5, tzinfo=timezone.utc))   # exact match
    _order(db, imp, "A2", 200.0, datetime(2026, 7, 6, tzinfo=timezone.utc))   # revenue diff
    _order(db, imp, "A3", 50.0, datetime(2026, 7, 7, tzinfo=timezone.utc))    # missing from GA4
    db.commit()

    txn_response = {
        "rows": [
            {"dimensionValues": [{"value": "A1"}, {"value": "google / cpc"}], "metricValues": [{"value": "100.0"}]},
            {"dimensionValues": [{"value": "A2"}, {"value": "facebook / paid"}], "metricValues": [{"value": "210.0"}]},
            {"dimensionValues": [{"value": "B1"}, {"value": "direct / none"}], "metricValues": [{"value": "75.0"}]},
        ]
    }
    sessions_response = {
        "dimensionHeaders": [{"name": "sessionSourceMedium"}],
        "metricHeaders": [{"name": "sessions"}],
        "rows": [
            {"dimensionValues": [{"value": "google / cpc"}], "metricValues": [{"value": "500"}]},
            {"dimensionValues": [{"value": "facebook / paid"}], "metricValues": [{"value": "300"}]},
        ],
    }
    stub = make_run_report_stub({
        ("transactionId", "sessionSourceMedium"): txn_response,
        ("sessionSourceMedium",): sessions_response,
    })
    monkeypatch.setattr("app.services.site_analytics_service.google_oauth_client.run_report", stub)

    out = svc.reconciliation(db, SiteAnalyticsFilter(date_from=date(2026, 7, 1), date_to=date(2026, 7, 10)))

    assert out.matched_count == 2
    assert out.missing_from_ga4_count == 1
    assert out.missing_from_bosla_count == 1
    assert out.revenue_diff_count == 1  # A2: 210 vs 200

    matched_by_number = {m.order_number: m for m in out.matched}
    assert matched_by_number["A1"].difference == 0.0
    assert matched_by_number["A2"].difference == 10.0
    assert out.missing_from_ga4[0].order_number == "A3"
    assert out.missing_from_bosla[0].order_number == "B1"

    by_source = {r.dimensions["sessionSourceMedium"]: r.metrics for r in out.conversion_by_source}
    assert by_source["google / cpc"]["sessions"] == 500
    assert by_source["google / cpc"]["purchases"] == 1
    assert by_source["google / cpc"]["revenue"] == 100.0
    assert by_source["facebook / paid"]["purchases"] == 1
    # "direct / none" has a purchase but no session row in the top-N — still reported.
    assert by_source["direct / none"]["sessions"] == 0
    assert by_source["direct / none"]["purchases"] == 1


def test_reconciliation_with_no_orders_and_no_ga4_transactions_is_empty(db, monkeypatch):
    _connected_row(db)
    monkeypatch.setattr(
        "app.services.site_analytics_service.google_oauth_client.run_report",
        lambda access_token, property_id, body: {"rows": []},
    )
    out = svc.reconciliation(db, SiteAnalyticsFilter(date_from=date(2026, 7, 1), date_to=date(2026, 7, 10)))
    assert out.matched_count == 0
    assert out.missing_from_ga4_count == 0
    assert out.missing_from_bosla_count == 0
    assert out.conversion_by_source == []


def test_bosla_reconciliation_orders_are_store_isolated(db):
    import_a = _import(db)
    import_b = Import(
        store_id=2,
        original_filename="b.xlsx",
        stored_filename="b",
        file_hash="B",
        file_size=1,
        file_type="xlsx",
        status="COMPLETED",
    )
    db.add(import_b)
    db.flush()
    _order(
        db,
        import_a,
        "STORE-A",
        100,
        datetime(2026, 7, 5, tzinfo=timezone.utc),
    )
    order_b = _order(
        db,
        import_b,
        "STORE-B",
        200,
        datetime(2026, 7, 5, tzinfo=timezone.utc),
    )
    order_b.store_id = 2
    db.commit()

    with store_scope(1):
        store_a = svc._fetch_bosla_orders(db, F_NO_COMPARE)
    with store_scope(2):
        store_b = svc._fetch_bosla_orders(db, F_NO_COMPARE)

    assert store_a == {"STORE-A": 100.0}
    assert store_b == {"STORE-B": 200.0}


# --------------------------------------------------------------------------- #
# HTTP-level: guards + RBAC wired through the routes
# --------------------------------------------------------------------------- #
@pytest.fixture()
def http_client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    ga4_service._token_cache.clear()
    svc.clear_report_cache()
    engine = create_engine(f"sqlite:///{tmp_path / 'site_analytics.db'}")
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    def override_db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    with TestSession() as db:
        db.add(User(name="Viewer", email="viewer@example.com",
                    password_hash=hash_password(PASSWORD), role="viewer", is_active=True))
        db.commit()

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as c:
            yield c
    finally:
        app.dependency_overrides.pop(get_db, None)
        ga4_service._token_cache.clear()
        svc.clear_report_cache()


def _viewer_headers(client):
    r = client.post("/api/auth/login", json={"email": "viewer@example.com", "password": PASSWORD})
    token = r.json()["data"]["tokens"]["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_overview_endpoint_requires_date_params(http_client):
    headers = _viewer_headers(http_client)
    r = http_client.get("/api/site-analytics/overview", headers=headers)
    assert r.status_code == 422


def test_overview_endpoint_guards_when_not_connected(http_client):
    headers = _viewer_headers(http_client)
    r = http_client.get(
        "/api/site-analytics/overview",
        params={"date_from": "2026-07-01", "date_to": "2026-07-10"},
        headers=headers,
    )
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "GA4_NOT_CONNECTED"


def test_reconciliation_endpoint_requires_auth(http_client):
    r = http_client.get(
        "/api/site-analytics/reconciliation", params={"date_from": "2026-07-01", "date_to": "2026-07-10"}
    )
    assert r.status_code == 401
