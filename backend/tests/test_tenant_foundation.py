from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

import app.models  # noqa: F401
from app.core.config import settings
from app.core.security import create_token, hash_password
from app.database.session import Base, get_db
from app.main import app
from app.models.audit_log import AuditLog
from app.models.tenant import Organization, OrganizationMembership, Store, StoreMembership
from app.models.user import User
from app.services.tenant_bootstrap import bootstrap_default_tenant


@pytest.fixture()
def tenant_client(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_ENABLED", False)
    engine = create_engine(f"sqlite:///{tmp_path / 'tenants.db'}")
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, expire_on_commit=False)

    with TestSession() as db:
        admin = User(
            name="Admin",
            email="admin@example.com",
            password_hash=hash_password("Passw0rd!"),
            role="admin",
            is_active=True,
        )
        viewer = User(
            name="Viewer",
            email="viewer@example.com",
            password_hash=hash_password("Passw0rd!"),
            role="viewer",
            is_active=True,
        )
        outsider = User(
            name="Outsider",
            email="outsider@example.com",
            password_hash=hash_password("Passw0rd!"),
            role="admin",
            is_active=True,
        )
        db.add_all([admin, viewer, outsider])
        db.flush()
        org_a = Organization(name="Alpha", slug="alpha", is_active=True)
        org_b = Organization(name="Beta", slug="beta", is_active=True)
        db.add_all([org_a, org_b])
        db.flush()
        store_a = Store(
            organization_id=org_a.id,
            name="Alpha Store",
            slug="main",
            domain="alpha.example",
            timezone="Africa/Cairo",
            currency="EGP",
            is_active=True,
        )
        store_b = Store(
            organization_id=org_b.id,
            name="Beta Store",
            slug="main",
            timezone="Asia/Riyadh",
            currency="SAR",
            is_active=True,
        )
        db.add_all([store_a, store_b])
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
                OrganizationMembership(
                    organization_id=org_b.id,
                    user_id=outsider.id,
                    role="admin",
                    is_active=True,
                ),
            ]
        )
        db.flush()
        db.add(StoreMembership(
            store_id=store_a.id, user_id=viewer.id, role="viewer", is_active=True,
            granted_by_id=admin.id,
        ))
        db.commit()
        ids = {
            "admin": admin.id,
            "viewer": viewer.id,
            "outsider": outsider.id,
            "org_a": org_a.id,
            "org_b": org_b.id,
            "store_a": store_a.id,
            "store_b": store_b.id,
        }

    def override_db():
        with TestSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            client.session_factory = TestSession  # type: ignore[attr-defined]
            client.ids = ids  # type: ignore[attr-defined]
            yield client
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def _headers(user_id: int, role: str = "viewer") -> dict[str, str]:
    return {
        "Authorization": f"Bearer {create_token(user_id, 'access', {'role': role})}"
    }


def test_organization_crud_and_global_slug_uniqueness(tenant_client):
    client = tenant_client
    ids = client.ids
    admin = _headers(ids["admin"], "admin")
    outsider = _headers(ids["outsider"], "admin")

    listed = client.get("/api/organizations", headers=admin)
    assert listed.status_code == 200
    assert [row["slug"] for row in listed.json()["data"]] == ["alpha", "beta"]

    created = client.post(
        "/api/organizations",
        json={"name": "Gamma", "slug": "gamma"},
        headers=admin,
    )
    assert created.status_code == 200, created.text
    gamma = created.json()["data"]
    assert gamma["membership_role"] == "admin"

    duplicate = client.post(
        "/api/organizations",
        json={"name": "Duplicate", "slug": "alpha"},
        headers=admin,
    )
    assert duplicate.status_code == 422

    updated = client.patch(
        f"/api/organizations/{gamma['id']}",
        json={"name": "Gamma Renamed", "slug": "gamma-renamed"},
        headers=admin,
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["slug"] == "gamma-renamed"

    # Global administrators can manage every organization without a local membership.
    allowed = client.get(
        f"/api/organizations/{ids['org_a']}", headers=outsider
    )
    assert allowed.status_code == 200

    deactivated = client.patch(
        f"/api/organizations/{gamma['id']}",
        json={"is_active": False},
        headers=admin,
    )
    assert deactivated.status_code == 200
    assert client.get(
        f"/api/organizations/{gamma['id']}", headers=admin
    ).status_code == 404
    assert client.patch(
        f"/api/organizations/{gamma['id']}",
        json={"is_active": True},
        headers=admin,
    ).status_code == 200


def test_store_crud_normalization_and_cross_tenant_denial(tenant_client):
    client = tenant_client
    ids = client.ids
    admin = _headers(ids["admin"], "admin")
    outsider = _headers(ids["outsider"], "admin")
    viewer = _headers(ids["viewer"])
    base = f"/api/organizations/{ids['org_a']}/stores"

    created = client.post(
        base,
        json={
            "name": "Online",
            "slug": "online",
            "domain": "HTTPS://Shop.Example.COM/",
            "timezone": "Africa/Cairo",
            "currency": "egp",
        },
        headers=admin,
    )
    assert created.status_code == 200, created.text
    store = created.json()["data"]
    assert store["domain"] == "shop.example.com"
    assert store["currency"] == "EGP"

    assert client.post(
        base,
        json={
            "name": "Duplicate",
            "slug": "online",
            "timezone": "Africa/Cairo",
            "currency": "EGP",
        },
        headers=admin,
    ).status_code == 422
    assert client.post(
        base,
        json={
            "name": "Forbidden",
            "slug": "forbidden",
            "timezone": "Africa/Cairo",
            "currency": "EGP",
        },
        headers=viewer,
    ).status_code == 403

    # Swapping either organization or store id cannot cross a tenant boundary.
    assert client.get(
        f"{base}/{ids['store_b']}", headers=admin
    ).status_code == 404
    assert client.get(
        f"/api/organizations/{ids['org_a']}/stores/{ids['store_a']}",
        headers=outsider,
    ).status_code == 200

    assert client.patch(
        f"{base}/{store['id']}", json={"is_active": False}, headers=admin
    ).status_code == 200
    assert client.get(
        f"{base}/{store['id']}", headers=admin
    ).status_code == 404
    assert client.patch(
        f"{base}/{store['id']}", json={"is_active": True}, headers=admin
    ).status_code == 200


def test_membership_crud_duplicate_and_last_admin_protection(tenant_client):
    client = tenant_client
    ids = client.ids
    admin = _headers(ids["admin"], "admin")
    viewer = _headers(ids["viewer"])
    base = f"/api/organizations/{ids['org_a']}/memberships"

    assert client.get(base, headers=viewer).status_code == 403
    duplicate = client.post(
        base,
        json={"user_id": ids["viewer"], "role": "viewer"},
        headers=admin,
    )
    assert duplicate.status_code == 422

    added = client.post(
        base,
        json={"user_id": ids["outsider"], "role": "admin"},
        headers=admin,
    )
    assert added.status_code == 200
    membership_id = added.json()["data"]["id"]
    assert client.patch(
        f"{base}/{membership_id}",
        json={"role": "viewer"},
        headers=admin,
    ).status_code == 200

    rows = client.get(base, headers=admin).json()["data"]
    own = next(row for row in rows if row["user_id"] == ids["admin"])
    blocked = client.patch(
        f"{base}/{own['id']}",
        json={"is_active": False},
        headers=admin,
    )
    assert blocked.status_code == 422
    assert "last active" in blocked.json()["error"]["message_en"]


def test_auth_me_is_backward_compatible_and_tenant_enriched(tenant_client):
    client = tenant_client
    ids = client.ids
    response = client.get(
        "/api/auth/me", headers=_headers(ids["admin"], "admin")
    )
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["id"] == ids["admin"]
    assert data["role"] == "admin"
    assert data["organizations"][0]["membership_role"] == "global_admin"
    assert data["organizations"][0]["stores"][0]["id"] == ids["store_a"]
    assert data["default_organization_id"] == ids["org_a"]
    assert data["default_store_id"] == ids["store_a"]


def test_audit_trail_records_tenant_changes_without_secrets(tenant_client):
    client = tenant_client
    ids = client.ids
    admin = _headers(ids["admin"], "admin")
    client.patch(
        f"/api/organizations/{ids['org_a']}",
        json={"name": "Alpha Updated"},
        headers=admin,
    )
    with client.session_factory() as db:
        row = db.execute(
            select(AuditLog).where(AuditLog.action == "organizations.update")
        ).scalar_one()
    assert row.user_id == ids["admin"]
    assert row.entity_type == "organization"
    assert row.audit_metadata["changes"]["name"]["to"] == "Alpha Updated"
    assert "password" not in str(row.audit_metadata).lower()
    assert "token" not in str(row.audit_metadata).lower()


def test_bootstrap_is_idempotent_after_renaming(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'bootstrap.db'}")
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine, expire_on_commit=False)
    monkeypatch.setattr(settings, "FIRST_ADMIN_EMAIL", "bootstrap@example.com")
    with TestSession() as db:
        db.add(
            User(
                name="Bootstrap Admin",
                email="bootstrap@example.com",
                password_hash="not-used",
                role="admin",
                is_active=True,
            )
        )
        db.commit()
        organization, store, membership = bootstrap_default_tenant(db)
        organization.name = "Renamed Organization"
        organization.slug = "renamed"
        store.name = "Renamed Store"
        store.slug = "renamed"
        db.commit()
        second = bootstrap_default_tenant(db)
        assert (second[0].id, second[1].id, second[2].id) == (
            organization.id,
            store.id,
            membership.id,
        )
        assert db.scalar(select(func.count(Organization.id))) == 1
        assert db.scalar(select(func.count(Store.id))) == 1
        assert db.scalar(select(func.count(OrganizationMembership.id))) == 1
        assert db.scalar(select(func.count(User.id))) == 1
    engine.dispose()
