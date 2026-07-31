# ruff: noqa: F811
from __future__ import annotations

from sqlalchemy import select

from app.core.config import settings
from app.core.security import create_token
from app.models.audit_log import AuditLog
from app.models.tenant import StoreMembership
from tests.test_tenant_foundation import tenant_client  # noqa: F401


def _headers(user_id: int, role: str = "viewer") -> dict[str, str]:
    return {
        "Authorization": f"Bearer {create_token(user_id, 'access', {'role': role})}"
    }


def test_store_summary_domain_uniqueness_and_last_active_guard(tenant_client):
    client = tenant_client
    ids = client.ids
    admin = _headers(ids["admin"], "admin")
    base = f"/api/organizations/{ids['org_a']}/stores"

    created = client.post(
        base,
        json={
            "name": "Cairo Shop",
            "slug": "cairo-shop",
            "domain": "HTTPS://SHOP.EXAMPLE.COM/",
            "platform": "shopify",
            "country": "eg",
            "timezone": "Africa/Cairo",
            "currency": "egp",
        },
        headers=admin,
    )
    assert created.status_code == 200, created.text
    row = created.json()["data"]
    assert (row["domain"], row["platform"], row["country"]) == (
        "shop.example.com",
        "shopify",
        "EG",
    )

    duplicate_domain = client.post(
        base,
        json={
            "name": "Duplicate domain",
            "slug": "different-slug",
            "domain": "shop.example.com",
            "platform": "custom",
            "country": "SA",
            "timezone": "Asia/Riyadh",
            "currency": "SAR",
        },
        headers=admin,
    )
    assert duplicate_domain.status_code == 422

    summary = client.get(base, headers=admin)
    assert summary.status_code == 200
    selected = next(item for item in summary.json()["data"] if item["id"] == row["id"])
    assert selected["data_source"] == "MANUAL_UPLOAD"
    assert selected["connection_status"] == "not_connected"
    assert selected["order_count"] == selected["customer_count"] == 0
    assert selected["last_import_at"] is None

    assert client.patch(
        f"{base}/{row['id']}", json={"is_active": False}, headers=admin
    ).status_code == 200
    blocked = client.patch(
        f"{base}/{ids['store_a']}", json={"is_active": False}, headers=admin
    )
    assert blocked.status_code == 422
    assert "last active" in blocked.json()["error"]["message_en"]


def test_store_writes_are_admin_only_and_audited(tenant_client):
    client = tenant_client
    ids = client.ids
    viewer = _headers(ids["viewer"])
    admin = _headers(ids["admin"], "admin")
    base = f"/api/organizations/{ids['org_a']}/stores"

    assert client.post(
        base,
        json={
            "name": "Denied",
            "slug": "denied",
            "platform": "custom",
            "country": "SA",
            "timezone": "Asia/Riyadh",
            "currency": "SAR",
        },
        headers=viewer,
    ).status_code == 403

    created = client.post(
        base,
        json={
            "name": "Audited",
            "slug": "audited",
            "platform": "salla",
            "country": "SA",
            "timezone": "Asia/Riyadh",
            "currency": "SAR",
        },
        headers=admin,
    ).json()["data"]
    client.patch(
        f"{base}/{created['id']}", json={"name": "Audited Updated"}, headers=admin
    )
    with client.session_factory() as db:
        actions = db.execute(
            select(AuditLog.action).where(AuditLog.entity_id == created["id"])
        ).scalars().all()
    assert "stores.create" in actions
    assert "stores.update" in actions


def test_create_store_can_assign_existing_org_members(tenant_client):
    client = tenant_client
    ids = client.ids
    admin = _headers(ids["admin"], "admin")
    base = f"/api/organizations/{ids['org_a']}/stores"

    created = client.post(
        base,
        json={
            "name": "Shared Store",
            "slug": "shared-store",
            "platform": "custom",
            "country": "SA",
            "timezone": "Asia/Riyadh",
            "currency": "SAR",
            "member_user_ids": [ids["viewer"]],
        },
        headers=admin,
    )
    assert created.status_code == 200, created.text

    with client.session_factory() as db:
        membership = db.execute(
            select(StoreMembership).where(
                StoreMembership.store_id == created.json()["data"]["id"],
                StoreMembership.user_id == ids["viewer"],
            )
        ).scalar_one()

    assert membership.role == "viewer"
    assert membership.is_active is True


def test_external_connectors_are_closed_by_default(tenant_client, monkeypatch):
    client = tenant_client
    ids = client.ids
    monkeypatch.setattr(settings, "EXTERNAL_CONNECTORS_ENABLED", False)
    headers = {
        **_headers(ids["admin"], "admin"),
        "X-Organization-ID": str(ids["org_a"]),
        "X-Store-ID": str(ids["store_a"]),
    }
    response = client.post("/api/integrations/ga4/oauth/start", headers=headers)
    assert response.status_code == 403
    assert "available later" in response.json()["error"]["message_en"]
