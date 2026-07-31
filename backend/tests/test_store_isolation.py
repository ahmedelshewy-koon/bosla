from __future__ import annotations

from io import BytesIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from sqlalchemy import create_engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.config import settings
from app.core.security import create_token, hash_password
from app.database.session import Base, get_db
from app.main import app
from app.models.customer import Customer
from app.models.imports import Import
from app.models.integration import Integration
from app.models.order import Order
from app.models.tenant import Organization, OrganizationMembership, Store, StoreMembership
from app.models.user import User

pytestmark = pytest.mark.phase2_store_context


@pytest.fixture()
def isolated_client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    engine = create_engine(f"sqlite:///{tmp_path / 'store-isolation.db'}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, expire_on_commit=False)

    with Session() as db:
        admin = User(
            name="Admin",
            email="admin@stores.test",
            password_hash=hash_password("Passw0rd!"),
            role="admin",
            is_active=True,
        )
        viewer = User(
            name="Viewer",
            email="viewer@stores.test",
            password_hash=hash_password("Passw0rd!"),
            role="viewer",
            is_active=True,
        )
        db.add_all([admin, viewer])
        db.flush()
        org_a = Organization(name="Org A", slug="org-a", is_active=True)
        org_b = Organization(name="Org B", slug="org-b", is_active=True)
        db.add_all([org_a, org_b])
        db.flush()
        store_a = Store(
            organization_id=org_a.id,
            name="Store A",
            slug="store-a",
            timezone="Africa/Cairo",
            currency="EGP",
            is_active=True,
        )
        store_b = Store(
            organization_id=org_a.id,
            name="Store B",
            slug="store-b",
            timezone="Africa/Cairo",
            currency="EGP",
            is_active=True,
        )
        store_c = Store(
            organization_id=org_b.id,
            name="Store C",
            slug="store-c",
            timezone="Africa/Cairo",
            currency="EGP",
            is_active=True,
        )
        db.add_all([store_a, store_b, store_c])
        db.flush()
        db.add_all(
            [
                OrganizationMembership(
                    organization_id=org_a.id,
                    user_id=admin.id,
                    role="admin",
                    is_active=True,
                ),
                OrganizationMembership(
                    organization_id=org_a.id,
                    user_id=viewer.id,
                    role="viewer",
                    is_active=True,
                ),
            ]
        )
        db.add(StoreMembership(
            store_id=store_a.id, user_id=viewer.id, role="viewer",
            is_active=True, granted_by_id=admin.id,
        ))
        db.flush()
        import_a = _import(store_a.id, "a.xlsx", "a" * 64)
        import_b = _import(store_b.id, "b.xlsx", "b" * 64)
        db.add_all([import_a, import_b])
        db.flush()
        order_a = _order(store_a.id, import_a.id, "A-ONLY", 100)
        order_a_shared = _order(store_a.id, import_a.id, "SHARED", 50)
        order_b = _order(store_b.id, import_b.id, "B-ONLY", 200)
        order_b_shared = _order(store_b.id, import_b.id, "SHARED", 75)
        db.add_all([order_a, order_a_shared, order_b, order_b_shared])
        db.add_all(
            [
                Integration(
                    store_id=store_a.id,
                    provider="ga4",
                    display_name="GA4 A",
                    status="connected",
                    enabled=True,
                    ga4_property_id="111111",
                    ga4_property_name="Store A Property",
                ),
                Integration(
                    store_id=store_b.id,
                    provider="ga4",
                    display_name="GA4 B",
                    status="connected",
                    enabled=True,
                    ga4_property_id="222222",
                    ga4_property_name="Store B Property",
                ),
            ]
        )
        db.add_all(
            [
                _customer(store_a.id, import_a.id, "SHARED-CUSTOMER"),
                _customer(store_b.id, import_b.id, "SHARED-CUSTOMER"),
            ]
        )
        db.commit()
        ids = {
            "admin": admin.id,
            "viewer": viewer.id,
            "org_a": org_a.id,
            "org_b": org_b.id,
            "store_a": store_a.id,
            "store_b": store_b.id,
            "store_c": store_c.id,
            "import_a": import_a.id,
            "import_b": import_b.id,
            "order_a": order_a.id,
            "order_b": order_b.id,
        }

    def override_db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            client.ids = ids  # type: ignore[attr-defined]
            client.session_factory = Session  # type: ignore[attr-defined]
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def _import(store_id: int, filename: str, digest: str) -> Import:
    return Import(
        store_id=store_id,
        original_filename=filename,
        stored_filename=filename,
        file_hash=digest,
        file_size=1,
        file_type="xlsx",
        source_type="MANUAL_UPLOAD",
        status="COMPLETED",
    )


def _order(store_id: int, import_id: int, number: str, total: float) -> Order:
    return Order(
        store_id=store_id,
        import_id=import_id,
        order_number=number,
        order_status_normalized="COMPLETED",
        order_total=total,
        total_source="original",
        cost_source="missing",
        profit_source="missing",
    )


def _customer(store_id: int, import_id: int, key: str) -> Customer:
    return Customer(
        store_id=store_id,
        import_id=import_id,
        customer_key=key,
        display_name=key,
    )


def _headers(ids, store: str, user: str = "admin") -> dict[str, str]:
    role = "admin" if user == "admin" else "viewer"
    return {
        "Authorization": (
            f"Bearer {create_token(ids[user], 'access', {'role': role})}"
        ),
        "X-Organization-ID": str(ids["org_a"]),
        "X-Store-ID": str(ids[store]),
    }


def test_store_lists_and_drilldowns_are_isolated(isolated_client):
    client = isolated_client
    ids = client.ids
    a = client.get("/api/orders", headers=_headers(ids, "store_a"))
    b = client.get("/api/orders", headers=_headers(ids, "store_b"))
    assert a.status_code == b.status_code == 200
    a_numbers = {row["order_number"] for row in a.json()["data"]["items"]}
    b_numbers = {row["order_number"] for row in b.json()["data"]["items"]}
    assert a_numbers == {"A-ONLY", "SHARED"}
    assert b_numbers == {"B-ONLY", "SHARED"}
    assert client.get(
        f"/api/orders/{ids['order_b']}",
        headers=_headers(ids, "store_a"),
    ).status_code == 404


def test_global_admin_can_cross_memberships_but_mismatched_ids_are_denied(isolated_client):
    client = isolated_client
    ids = client.ids
    denied = _headers(ids, "store_a")
    denied["X-Organization-ID"] = str(ids["org_b"])
    denied["X-Store-ID"] = str(ids["store_c"])
    assert client.get("/api/orders", headers=denied).status_code == 200

    mismatch = _headers(ids, "store_a")
    mismatch["X-Store-ID"] = str(ids["store_c"])
    assert client.get("/api/orders", headers=mismatch).status_code == 404


def test_order_and_customer_identity_are_unique_only_within_store(isolated_client):
    client = isolated_client
    ids = client.ids
    with client.session_factory() as db:
        # The fixture already proves identical values are accepted across stores.
        assert db.scalars(
            select(Order).where(Order.order_number == "SHARED")
        ).all().__len__() == 2
        assert db.scalars(
            select(Customer).where(Customer.customer_key == "SHARED-CUSTOMER")
        ).all().__len__() == 2
        db.add(_order(ids["store_a"], ids["import_a"], "SHARED", 1))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.add(
            _customer(
                ids["store_a"], ids["import_a"], "SHARED-CUSTOMER"
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()


def test_exports_are_store_isolated(isolated_client):
    client = isolated_client
    ids = client.ids
    response = client.post(
        "/api/exports/orders/excel", headers=_headers(ids, "store_a")
    )
    assert response.status_code == 200
    workbook = load_workbook(BytesIO(response.content), read_only=True)
    text = "\n".join(
        str(cell)
        for sheet in workbook.worksheets
        for row in sheet.iter_rows(values_only=True)
        for cell in row
        if cell is not None
    )
    assert "A-ONLY" in text
    assert "B-ONLY" not in text


def test_inactive_store_or_organization_is_rejected(isolated_client):
    client = isolated_client
    ids = client.ids
    with client.session_factory() as db:
        db.get(Store, ids["store_a"]).is_active = False
        db.commit()
    assert client.get(
        "/api/orders", headers=_headers(ids, "store_a")
    ).status_code == 404

    with client.session_factory() as db:
        db.get(Store, ids["store_a"]).is_active = True
        db.get(Organization, ids["org_a"]).is_active = False
        db.commit()
    assert client.get(
        "/api/orders", headers=_headers(ids, "store_a")
    ).status_code == 404


def test_viewer_cannot_upload_or_modify_store_data(isolated_client):
    client = isolated_client
    ids = client.ids
    response = client.post(
        "/api/imports/upload",
        files={"file": ("empty.csv", b"a,b\n", "text/csv")},
        headers=_headers(ids, "store_a", user="viewer"),
    )
    assert response.status_code == 403


def test_ga4_status_is_store_scoped_and_cross_org_swap_is_denied(isolated_client):
    client = isolated_client
    ids = client.ids
    status_a = client.get(
        "/api/integrations/ga4/status",
        headers=_headers(ids, "store_a"),
    )
    status_b = client.get(
        "/api/integrations/ga4/status",
        headers=_headers(ids, "store_b"),
    )
    assert status_a.status_code == 200
    assert status_b.status_code == 200
    assert status_a.json()["data"]["ga4_property_id"] == "111111"
    assert status_b.json()["data"]["ga4_property_id"] == "222222"

    swapped = _headers(ids, "store_a")
    swapped["X-Organization-ID"] = str(ids["org_b"])
    denied = client.get(
        "/api/integrations/ga4/status",
        headers=swapped,
    )
    assert denied.status_code == 404


def test_integrations_list_and_custom_integrations_are_store_scoped(isolated_client):
    client = isolated_client
    ids = client.ids

    list_a = client.get("/api/integrations", headers=_headers(ids, "store_a"))
    list_b = client.get("/api/integrations", headers=_headers(ids, "store_b"))
    assert list_a.status_code == list_b.status_code == 200
    # Both stores' GA4 rows come from the fixture's per-store Integration
    # rows, not a shared/global catalog entry.
    assert next(r for r in list_a.json()["data"] if r["provider"] == "ga4")["status"] == "connected"
    assert next(r for r in list_b.json()["data"] if r["provider"] == "ga4")["status"] == "connected"

    created = client.post(
        "/api/integrations/custom",
        headers=_headers(ids, "store_a"),
        json={
            "display_name": "Store A Only API",
            "base_url": "https://api.example.com",
            "auth_type": "none",
        },
    )
    assert created.status_code == 200, created.text
    provider = created.json()["data"]["provider"]

    # A custom integration connected while scoped to store A must not appear
    # in store B's catalog — connecting something in one store must not leak
    # into another store on the same organization.
    list_b_after = client.get("/api/integrations", headers=_headers(ids, "store_b"))
    assert all(row["provider"] != provider for row in list_b_after.json()["data"])
    assert client.get(
        f"/api/integrations/{provider}", headers=_headers(ids, "store_b")
    ).status_code == 404

    list_a_after = client.get("/api/integrations", headers=_headers(ids, "store_a"))
    assert any(row["provider"] == provider for row in list_a_after.json()["data"])
    assert client.get(
        f"/api/integrations/{provider}", headers=_headers(ids, "store_a")
    ).status_code == 200
