from app.core.permissions import Permission, permits
from app.models.audit_log import AuditLog
from app.models.tenant import StoreMembership
from app.models.user import User
from sqlalchemy import select

from tests.test_tenant_foundation import _headers, tenant_client  # noqa: F401


def test_permission_matrix():
    assert permits(global_role="admin", organization_role=None, store_role=None, permission=Permission.MANAGE_USERS)
    assert permits(global_role="viewer", organization_role="admin", store_role=None, permission=Permission.MANAGE_USERS)
    assert permits(global_role="viewer", organization_role="viewer", store_role="analyst", permission=Permission.UPLOAD)
    assert not permits(global_role="viewer", organization_role="viewer", store_role="viewer", permission=Permission.UPLOAD)


def test_directory_create_filter_update_and_audit(tenant_client):  # noqa: F811
    client, ids = tenant_client, tenant_client.ids
    headers = _headers(ids["admin"], "admin")
    base = f"/api/organizations/{ids['org_a']}/users"
    created = client.post(base, headers=headers, json={
        "name": "  Phase Five  ", "email": " PHASE5@Example.COM ",
        "organization_role": "viewer",
        "stores": [{"store_id": ids["store_a"], "role": "analyst"}],
    })
    assert created.status_code == 200, created.text
    assert created.json()["data"]["invite_status"] == "not_created"
    user_id = created.json()["data"]["id"]

    listed = client.get(base, headers=headers, params={"q": "phase5", "store_id": ids["store_a"]})
    assert listed.status_code == 200
    item = listed.json()["data"]["items"][0]
    assert item["email"] == "phase5@example.com"
    assert item["stores"][0]["role"] == "analyst"
    assert item["invite_status"] == "not_created"

    updated = client.put(f"{base}/{user_id}", headers=headers, json={
        "organization_role": "viewer", "is_active": True,
        "stores": [{"store_id": ids["store_a"], "role": "viewer"}],
    })
    assert updated.status_code == 200, updated.text
    with client.session_factory() as db:
        user = db.get(User, user_id)
        assert user is not None and user.password_hash and user.password_hash != "password"
        assert db.execute(select(StoreMembership).where(
            StoreMembership.user_id == user_id
        )).scalar_one().role == "viewer"
        assert db.execute(select(AuditLog).where(
            AuditLog.entity_type == "organization_user",
            AuditLog.entity_id == user_id,
        )).scalars().all()


def test_cross_organization_store_and_last_admin_are_protected(tenant_client):  # noqa: F811
    client, ids = tenant_client, tenant_client.ids
    headers = _headers(ids["admin"], "admin")
    base = f"/api/organizations/{ids['org_a']}/users"
    bad_store = client.post(base, headers=headers, json={
        "name": "Bad", "email": "bad@example.com",
        "stores": [{"store_id": ids["store_b"], "role": "admin"}],
    })
    assert bad_store.status_code == 422
    last_admin = client.put(f"{base}/{ids['admin']}", headers=headers, json={
        "organization_role": "viewer",
    })
    assert last_admin.status_code == 422
