"""Tests for Phase 6 — Secure Invitations & Account Activation."""

from __future__ import annotations

import hashlib
import threading

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.core.exceptions import ValidationAppError
from app.core.security import hash_password, verify_password
from app.database.session import Base
from app.models.audit_log import AuditLog
from app.models.invitation import InvitationStatus
from app.models.tenant import Organization, OrganizationMembership, Store, StoreMembership
from app.models.user import User
from app.services import email_service, invitation_service
from tests.test_tenant_foundation import _headers, tenant_client  # noqa: F401


@pytest.fixture
def db_session(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'invitations_test.db'}")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def test_setup(db_session):
    creator = User(
        name="Org Admin",
        email="orgadmin@example.com",
        password_hash=hash_password("AdminPass123!"),
        role="viewer",
        is_active=True,
    )
    db_session.add(creator)
    db_session.flush()

    org = Organization(name="Acme Corp", slug="acme-corp", is_active=True)
    db_session.add(org)
    db_session.flush()

    creator_membership = OrganizationMembership(
        organization_id=org.id, user_id=creator.id, role="admin", is_active=True
    )
    db_session.add(creator_membership)

    store = Store(
        organization_id=org.id,
        name="Main Store",
        slug="main-store",
        timezone="UTC",
        currency="USD",
        is_active=True,
    )
    db_session.add(store)
    db_session.flush()

    target_user = User(
        name="Invited Member",
        email="newuser@example.com",
        password_hash=hash_password("OpaqueInitialPassword"),
        role="viewer",
        is_active=False,
        created_by_id=creator.id,
    )
    db_session.add(target_user)
    db_session.flush()

    target_membership = OrganizationMembership(
        organization_id=org.id, user_id=target_user.id, role="viewer", is_active=True
    )
    store_grant = StoreMembership(
        store_id=store.id, user_id=target_user.id, role="viewer", is_active=True
    )
    db_session.add(target_membership)
    db_session.add(store_grant)
    db_session.commit()

    return {
        "creator": creator,
        "organization": org,
        "store": store,
        "user": target_user,
    }


def test_token_generation_and_hashing(test_setup, db_session):
    setup = test_setup
    raw_token, inv = invitation_service.issue_invitation(
        db_session,
        user=setup["user"],
        organization=setup["organization"],
        creator=setup["creator"],
    )
    db_session.commit()

    assert raw_token is not None
    assert len(raw_token) >= 32
    assert inv.token_hash != raw_token
    expected_hash = hashlib.sha256(raw_token.encode("utf-8")).hexdigest()
    assert inv.token_hash == expected_hash
    assert inv.status == InvitationStatus.PENDING.value


def test_check_invitation_valid_and_invalid(test_setup, db_session):
    setup = test_setup
    raw_token, _ = invitation_service.issue_invitation(
        db_session,
        user=setup["user"],
        organization=setup["organization"],
        creator=setup["creator"],
    )
    db_session.commit()

    check_valid = invitation_service.check_invitation(db_session, raw_token)
    assert check_valid["is_valid"] is True
    assert check_valid["email"] == "newuser@example.com"
    assert check_valid["organization_name"] == "Acme Corp"

    check_invalid = invitation_service.check_invitation(db_session, "non_existent_raw_token")
    assert check_invalid["is_valid"] is False
    assert check_invalid["reason"] == "invalid_token"


def test_invitation_expiry(test_setup, db_session):
    setup = test_setup
    raw_token, inv = invitation_service.issue_invitation(
        db_session,
        user=setup["user"],
        organization=setup["organization"],
        creator=setup["creator"],
        expires_hours=-1,
    )
    db_session.commit()

    check = invitation_service.check_invitation(db_session, raw_token)
    assert check["is_valid"] is False
    assert check["reason"] == "expired"

    with pytest.raises(Exception, match="انتهت صلاحية|expired"):
        invitation_service.accept_invitation(db_session, raw_token, "StrongPass123!")


def test_resend_invitation_supersedes_old_token(test_setup, db_session):
    setup = test_setup
    old_raw, old_inv = invitation_service.issue_invitation(
        db_session,
        user=setup["user"],
        organization=setup["organization"],
        creator=setup["creator"],
    )
    db_session.commit()

    new_raw, new_inv = invitation_service.resend_invitation(
        db_session,
        invitation_id=old_inv.id,
        organization_id=setup["organization"].id,
        actor=setup["creator"],
    )
    db_session.commit()

    check_old = invitation_service.check_invitation(db_session, old_raw)
    assert check_old["is_valid"] is False
    assert check_old["reason"] == "superseded"

    check_new = invitation_service.check_invitation(db_session, new_raw)
    assert check_new["is_valid"] is True


def test_cancel_invitation(test_setup, db_session):
    setup = test_setup
    raw_token, inv = invitation_service.issue_invitation(
        db_session,
        user=setup["user"],
        organization=setup["organization"],
        creator=setup["creator"],
    )
    db_session.commit()

    invitation_service.cancel_invitation(
        db_session,
        invitation_id=inv.id,
        organization_id=setup["organization"].id,
        actor=setup["creator"],
    )
    db_session.commit()

    check = invitation_service.check_invitation(db_session, raw_token)
    assert check["is_valid"] is False
    assert check["reason"] == "cancelled"


def test_successful_invitation_acceptance(test_setup, db_session):
    setup = test_setup
    raw_token, inv = invitation_service.issue_invitation(
        db_session,
        user=setup["user"],
        organization=setup["organization"],
        creator=setup["creator"],
    )
    db_session.commit()

    assert setup["user"].is_active is False

    accepted_user = invitation_service.accept_invitation(
        db_session, raw_token, "NewUserSecurePass123!"
    )
    db_session.commit()

    assert accepted_user.id == setup["user"].id
    assert accepted_user.is_active is True
    assert verify_password("NewUserSecurePass123!", accepted_user.password_hash)

    db_session.refresh(inv)
    assert inv.status == InvitationStatus.ACCEPTED.value
    assert inv.accepted_at is not None

    with pytest.raises(Exception, match="تم تفعيل الحساب|already accepted"):
        invitation_service.accept_invitation(
            db_session, raw_token, "AnotherPass123!"
        )


def test_password_policy_rejections(test_setup, db_session):
    setup = test_setup
    raw_token, _ = invitation_service.issue_invitation(
        db_session,
        user=setup["user"],
        organization=setup["organization"],
        creator=setup["creator"],
    )
    db_session.commit()

    with pytest.raises(Exception, match="8 أحرف|8 characters"):
        invitation_service.accept_invitation(db_session, raw_token, "123")

    with pytest.raises(Exception, match="شائعة|common"):
        invitation_service.accept_invitation(db_session, raw_token, "12345678")

    with pytest.raises(Exception, match="البريد الإلكتروني|email"):
        invitation_service.accept_invitation(db_session, raw_token, "newuser@example.com")


def test_no_secrets_in_audit_logs(test_setup, db_session):
    setup = test_setup
    raw_token, inv = invitation_service.issue_invitation(
        db_session,
        user=setup["user"],
        organization=setup["organization"],
        creator=setup["creator"],
    )
    db_session.commit()

    invitation_service.accept_invitation(db_session, raw_token, "ValidSecurePass99")
    db_session.commit()

    audit_logs = db_session.execute(
        select(AuditLog).where(AuditLog.entity_type == "invitation")
    ).scalars().all()

    assert len(audit_logs) >= 2
    for log in audit_logs:
        meta = str(log.audit_metadata)
        assert raw_token not in meta
        assert "ValidSecurePass99" not in meta
        assert inv.token_hash not in meta


def test_email_service_capture():
    provider = email_service.ConsoleEmailProvider()
    sent = provider.send_email(
        to_email="test@example.com",
        subject="Test Subject",
        body_text="Hello text",
        body_html="<p>Hello html</p>",
    )
    assert sent is True
    assert len(provider.sent_messages) == 1
    assert provider.sent_messages[0].to_email == "test@example.com"


def test_delivery_failure_records_status_and_audit(test_setup, db_session, monkeypatch):
    setup = test_setup
    raw_token, invitation = invitation_service.issue_invitation(
        db_session,
        user=setup["user"],
        organization=setup["organization"],
        creator=setup["creator"],
    )
    db_session.commit()

    def fail_send_email(*, to_email, subject, body_text, body_html):
        return False

    monkeypatch.setattr(email_service.email_provider, "send_email", fail_send_email)
    sent = invitation_service.deliver_invitation_email(
        db_session,
        invitation,
        raw_token,
        sender_name=setup["creator"].name,
        locale="ar",
    )
    db_session.commit()

    assert sent is False
    db_session.refresh(invitation)
    assert invitation.delivery_status == "failed"
    assert invitation.delivery_error == "Delivery failed."

    audit_log = db_session.execute(
        select(AuditLog).where(AuditLog.action == "invitation_send_failed")
    ).scalar_one_or_none()
    assert audit_log is not None
    assert audit_log.audit_metadata.get("delivery_status") == "failed"
    assert "Delivery failed" in str(audit_log.audit_metadata.get("delivery_error", ""))


def test_concurrent_invitation_accept_one_wins(test_setup, db_session, tmp_path):
    setup = test_setup
    raw_token, _ = invitation_service.issue_invitation(
        db_session,
        user=setup["user"],
        organization=setup["organization"],
        creator=setup["creator"],
    )
    db_session.commit()

    db_path = db_session.get_bind().url.database
    engine = create_engine(
        f"sqlite:///{db_path}",
        connect_args={"check_same_thread": False, "timeout": 30},
    )
    SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)

    results: list[str] = []
    lock = threading.Lock()

    def attempt():
        with SessionLocal() as db:
            try:
                invitation_service.accept_invitation(db, raw_token, "RacePass1234!")
                db.commit()
                outcome = "success"
            except ValidationAppError:
                db.rollback()
                outcome = "failed"
            with lock:
                results.append(outcome)

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert results.count("success") == 1
    assert results.count("failed") == 1


def test_end_to_end_http_invitation_flow(tenant_client):  # noqa: F811
    client, ids = tenant_client, tenant_client.ids
    headers = _headers(ids["admin"], "admin")
    base = f"/api/organizations/{ids['org_a']}/users"

    # 1. Create invited user via API
    res = client.post(base, headers=headers, json={
        "name": "HTTP Invited User",
        "email": "http_invited@example.com",
        "organization_role": "viewer",
        "stores": [{"store_id": ids["store_a"], "role": "viewer"}],
    })
    assert res.status_code == 200, res.text
    payload = res.json()["data"]
    assert payload["invite_status"] == "pending"
    assert payload["activation_link"] is not None
    token = payload["activation_link"].split("/activate-account/")[1]

    # 2. Check token public API
    check_res = client.get(f"/api/auth/invitations/{token}")
    assert check_res.status_code == 200
    check_data = check_res.json()["data"]
    assert check_data["is_valid"] is True
    assert check_data["email"] == "http_invited@example.com"

    # 3. Accept invitation public API
    accept_res = client.post(f"/api/auth/invitations/{token}/accept", json={
        "password": "HttpPass1234!",
        "password_confirmation": "HttpPass1234!",
    })
    assert accept_res.status_code == 200, accept_res.text
    assert accept_res.json()["data"]["activated"] is True

    # 4. Attempt login with new credentials
    login_res = client.post("/api/auth/login", json={
        "email": "http_invited@example.com",
        "password": "HttpPass1234!",
    })
    assert login_res.status_code == 200, login_res.text
    assert login_res.json()["data"]["user"]["email"] == "http_invited@example.com"

    # 5. Verify re-accepting token fails
    re_accept = client.post(f"/api/auth/invitations/{token}/accept", json={
        "password": "HttpPass1234!",
    })
    assert re_accept.status_code == 422
