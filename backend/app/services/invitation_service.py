"""Invitation management service: generation, hashing, verification, acceptance, cancellation."""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Request
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.audit_taxonomy import AuditResult
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.password_policy import validate_password_strength
from app.core.security import hash_password
from app.models.invitation import InvitationDeliveryStatus, InvitationStatus, UserInvitation
from app.models.tenant import Organization, OrganizationMembership
from app.models.user import User
from app.services import auth_service, email_service
from app.services.audit_service import AuditService


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.strip().encode("utf-8")).hexdigest()


def generate_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, hash_token(raw)


def _audit(
    db: Session,
    actor_id: int | None,
    action: str,
    target_id: int | None,
    meta: dict | None = None,
    *,
    result: AuditResult = AuditResult.SUCCESS,
    request: Request | None = None,
) -> None:
    # NEVER store raw tokens, hashes, passwords, or JWTs in audit trail.
    meta = meta or {}
    AuditService.record(
        db, event_type=action, actor_id=actor_id,
        target_user_id=meta.get("target_user_id"), organization_id=meta.get("organization_id"),
        entity_type="invitation", entity_id=target_id, result=result, metadata=meta,
        request=request,
    )


def _record_delivery_result(
    db: Session,
    invitation: UserInvitation,
    success: bool,
    actor_id: int | None,
    error: str | None = None,
) -> None:
    invitation.delivery_status = (
        InvitationDeliveryStatus.SENT.value if success else InvitationDeliveryStatus.FAILED.value
    )
    invitation.delivery_error = error
    invitation.last_sent_at = _now()
    invitation.updated_at = _now()
    invitation.version += 1
    _audit(
        db,
        actor_id,
        "invitation_sent" if success else "invitation_send_failed",
        invitation.id,
        {
            "organization_id": invitation.organization_id,
            "target_user_id": invitation.user_id,
            "invitation_id": invitation.id,
            "delivery_status": invitation.delivery_status,
            **({"delivery_error": error} if error else {}),
        },
    )


def deliver_invitation_email(
    db: Session,
    invitation: UserInvitation,
    raw_token: str,
    sender_name: str | None = None,
    locale: str = "ar",
) -> bool:
    activation_link = f"/activate-account/{raw_token}"
    subject, body_text, body_html = email_service.build_invitation_email(
        to_name=invitation.user.name,
        org_name=invitation.organization.name,
        sender_name=sender_name,
        activation_link=activation_link,
        expires_at_str=invitation.expires_at.strftime("%Y-%m-%d %H:%M UTC"),
        locale=locale,
    )
    try:
        success = email_service.email_provider.send_email(
            to_email=invitation.user.email,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
        )
    except Exception:
        success = False
    error = None if success else "Delivery failed."
    _record_delivery_result(db, invitation, success, invitation.created_by_id, error)
    return success


def issue_invitation(
    db: Session,
    *,
    user: User,
    organization: Organization,
    creator: User,
    expires_hours: int = 24,
) -> tuple[str, UserInvitation]:
    """Issue a new invitation for a user. Supersedes any pending invitations for the user in this org."""
    # Mark prior pending invitations as superseded
    db.execute(
        update(UserInvitation)
        .where(
            UserInvitation.user_id == user.id,
            UserInvitation.organization_id == organization.id,
            UserInvitation.status == InvitationStatus.PENDING.value,
        )
        .values(
            status=InvitationStatus.SUPERSEDED.value,
            revoked_at=_now(),
            updated_at=_now(),
            version=UserInvitation.version + 1,
        )
    )

    raw_token, token_hash = generate_token()
    expires_at = _now() + timedelta(hours=expires_hours)

    invitation = UserInvitation(
        user_id=user.id,
        organization_id=organization.id,
        created_by_id=creator.id,
        token_hash=token_hash,
        status=InvitationStatus.PENDING.value,
        expires_at=expires_at,
        last_sent_at=_now(),
        delivery_status=InvitationDeliveryStatus.PENDING.value,
        delivery_error=None,
        created_at=_now(),
        updated_at=_now(),
    )
    db.add(invitation)
    db.flush()

    _audit(
        db,
        creator.id,
        "invitation_created",
        invitation.id,
        {
            "target_user_id": user.id,
            "organization_id": organization.id,
            "expires_at": expires_at.isoformat(),
        },
    )

    return raw_token, invitation


def resend_invitation(
    db: Session,
    invitation_id: int,
    organization_id: int,
    actor: User,
    expires_hours: int = 24,
) -> tuple[str, UserInvitation]:
    """Invalidate old invitation and issue a fresh invitation with a new token."""
    old_inv = db.execute(
        select(UserInvitation).where(
            UserInvitation.id == invitation_id,
            UserInvitation.organization_id == organization_id,
        )
    ).scalar_one_or_none()

    if old_inv is None:
        raise NotFoundError("الدعوة غير موجودة.", "Invitation not found.")

    target_user = db.get(User, old_inv.user_id)
    if target_user is None:
        raise NotFoundError("المستخدم غير موجود.", "User not found.")

    if target_user.is_active:
        raise ValidationAppError(
            "المستخدم مفعّل بالفعل.", "User account is already active."
        )

    # Invalidate previous invitation
    old_inv.status = InvitationStatus.SUPERSEDED.value
    old_inv.revoked_at = _now()
    old_inv.updated_at = _now()
    old_inv.version += 1

    raw_token, token_hash = generate_token()
    expires_at = _now() + timedelta(hours=expires_hours)

    new_inv = UserInvitation(
        user_id=target_user.id,
        organization_id=organization_id,
        created_by_id=actor.id,
        token_hash=token_hash,
        status=InvitationStatus.PENDING.value,
        expires_at=expires_at,
        last_sent_at=_now(),
        delivery_status=InvitationDeliveryStatus.PENDING.value,
        delivery_error=None,
        created_at=_now(),
        updated_at=_now(),
    )
    db.add(new_inv)
    db.flush()

    _audit(
        db,
        actor.id,
        "invitation_resent",
        new_inv.id,
        {
            "old_invitation_id": old_inv.id,
            "target_user_id": target_user.id,
            "organization_id": organization_id,
            "expires_at": expires_at.isoformat(),
        },
    )

    return raw_token, new_inv


def cancel_invitation(
    db: Session,
    invitation_id: int,
    organization_id: int,
    actor: User,
) -> UserInvitation:
    """Cancel a pending invitation."""
    invitation = db.execute(
        select(UserInvitation).where(
            UserInvitation.id == invitation_id,
            UserInvitation.organization_id == organization_id,
        )
    ).scalar_one_or_none()

    if invitation is None:
        raise NotFoundError("الدعوة غير موجودة.", "Invitation not found.")

    if invitation.status != InvitationStatus.PENDING.value:
        raise ValidationAppError(
            "الدعوة ليست في حالة معلقة للإلغاء.", "Invitation is not pending."
        )

    invitation.status = InvitationStatus.CANCELLED.value
    invitation.cancelled_at = _now()
    invitation.updated_at = _now()
    invitation.version += 1

    _audit(
        db,
        actor.id,
        "invitation_cancelled",
        invitation.id,
        {
            "target_user_id": invitation.user_id,
            "organization_id": organization_id,
        },
    )

    return invitation


def check_invitation(db: Session, raw_token: str) -> dict:
    """Public inspection endpoint helper for activation link status."""
    token_h = hash_token(raw_token)
    invitation = db.execute(
        select(UserInvitation).where(UserInvitation.token_hash == token_h)
    ).scalar_one_or_none()

    if invitation is None:
        return {
            "is_valid": False,
            "reason": "invalid_token",
            "message_ar": "رابط الدعوة غير صالح.",
            "message_en": "Invitation token is invalid.",
        }

    if invitation.status == InvitationStatus.CANCELLED.value:
        return {
            "is_valid": False,
            "reason": "cancelled",
            "message_ar": "تم إلغاء هذه الدعوة.",
            "message_en": "This invitation has been cancelled.",
        }

    if invitation.status == InvitationStatus.ACCEPTED.value:
        return {
            "is_valid": False,
            "reason": "already_accepted",
            "message_ar": "تم تفعيل الحساب باستخدام هذه الدعوة سلفًا.",
            "message_en": "This invitation has already been accepted.",
        }

    if invitation.status == InvitationStatus.SUPERSEDED.value:
        return {
            "is_valid": False,
            "reason": "superseded",
            "message_ar": "تم إصدار رابط دعوة أحدث لهذا الحساب.",
            "message_en": "A newer invitation link was issued for this account.",
        }

    if _aware(invitation.expires_at) <= _now():
        return {
            "is_valid": False,
            "reason": "expired",
            "message_ar": "انتهت صلاحية رابط الدعوة.",
            "message_en": "Invitation link has expired.",
        }

    user = db.get(User, invitation.user_id)
    org = db.get(Organization, invitation.organization_id)

    if user is None or org is None or not org.is_active:
        return {
            "is_valid": False,
            "reason": "invalid_tenant",
            "message_ar": "المنظمة أو المستخدم غير موجود.",
            "message_en": "Organization or user no longer exists.",
        }

    # Verify active organization membership exists
    org_membership = db.execute(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == org.id,
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active.is_(True),
        )
    ).scalar_one_or_none()

    if org_membership is None:
        return {
            "is_valid": False,
            "reason": "inactive_membership",
            "message_ar": "عضوية المستخدم في المنظمة غير نشطة.",
            "message_en": "Organization membership is inactive.",
        }

    return {
        "is_valid": True,
        "email": user.email,
        "user_name": user.name,
        "organization_name": org.name,
        "expires_at": invitation.expires_at.isoformat(),
    }


def accept_invitation(
    db: Session, raw_token: str, password: str, *, request: Request | None = None,
) -> User:
    """Accept invitation atomically with SELECT FOR UPDATE to prevent replay/race conditions."""
    token_h = hash_token(raw_token)
    stmt = select(UserInvitation).where(UserInvitation.token_hash == token_h)
    if db.bind and db.bind.dialect.name != "sqlite":
        stmt = stmt.with_for_update()

    invitation = db.execute(stmt).scalar_one_or_none()

    if invitation is None:
        _audit(db, None, "invitation_accepted", None, {"reason": "invalid_token"},
               result=AuditResult.BLOCKED, request=request)
        db.commit()
        raise ValidationAppError("رابط الدعوة غير صالح.", "Invalid invitation token.")

    if invitation.status == InvitationStatus.CANCELLED.value:
        _audit(db, None, "invitation_accepted", invitation.id,
               {"reason": "cancelled", "target_user_id": invitation.user_id,
                "organization_id": invitation.organization_id},
               result=AuditResult.BLOCKED, request=request)
        db.commit()
        raise ValidationAppError("تم إلغاء هذه الدعوة.", "Invitation has been cancelled.")

    if invitation.status == InvitationStatus.ACCEPTED.value:
        _audit(db, None, "invitation_accepted", invitation.id,
               {"reason": "already_accepted", "target_user_id": invitation.user_id,
                "organization_id": invitation.organization_id},
               result=AuditResult.BLOCKED, request=request)
        db.commit()
        raise ValidationAppError("تم تفعيل الحساب بالدعوة سلفًا.", "Invitation was already accepted.")

    if invitation.status == InvitationStatus.SUPERSEDED.value:
        _audit(db, None, "invitation_accepted", invitation.id,
               {"reason": "superseded", "target_user_id": invitation.user_id,
                "organization_id": invitation.organization_id},
               result=AuditResult.BLOCKED, request=request)
        db.commit()
        raise ValidationAppError(
            "تم إصدار رابط جديد للدعوة. يرجى استخدام أحدث رابط.",
            "This invitation was replaced by a newer link.",
        )

    if _aware(invitation.expires_at) <= _now():
        invitation.status = InvitationStatus.EXPIRED.value
        invitation.updated_at = _now()
        _audit(db, None, "invitation_accepted", invitation.id,
               {"reason": "expired", "target_user_id": invitation.user_id,
                "organization_id": invitation.organization_id},
               result=AuditResult.BLOCKED, request=request)
        db.commit()
        raise ValidationAppError("انتهت صلاحية رابط الدعوة.", "Invitation link has expired.")

    user = db.get(User, invitation.user_id)
    org = db.get(Organization, invitation.organization_id)

    if user is None or org is None or not org.is_active:
        raise ValidationAppError("بيانات الحساب غير متاحة للتفعيل.", "Account data unavailable for activation.")

    org_membership = db.execute(
        select(OrganizationMembership).where(
            OrganizationMembership.organization_id == org.id,
            OrganizationMembership.user_id == user.id,
            OrganizationMembership.is_active.is_(True),
        )
    ).scalar_one_or_none()

    if org_membership is None:
        raise ValidationAppError("عضوية المنظمة غير نشطة.", "Organization membership is inactive.")

    # Validate password strength against policy
    validate_password_strength(password, email=user.email, name=user.name)

    # Conditionally claim the invitation row, protecting concurrent acceptance.
    result = db.execute(
        update(UserInvitation)
        .where(
            UserInvitation.id == invitation.id,
            UserInvitation.status == InvitationStatus.PENDING.value,
        )
        .values(
            status=InvitationStatus.ACCEPTED.value,
            accepted_at=_now(),
            updated_at=_now(),
            version=UserInvitation.version + 1,
        )
    )
    if result.rowcount != 1:
        current = db.get(UserInvitation, invitation.id)
        if current is None:
            raise ValidationAppError("رابط الدعوة غير صالح.", "Invalid invitation token.")
        if current.status == InvitationStatus.CANCELLED.value:
            raise ValidationAppError("تم إلغاء هذه الدعوة.", "Invitation has been cancelled.")
        if current.status == InvitationStatus.ACCEPTED.value:
            raise ValidationAppError("تم تفعيل الحساب بالدعوة سلفًا.", "Invitation was already accepted.")
        if current.status == InvitationStatus.SUPERSEDED.value:
            raise ValidationAppError(
                "تم إصدار رابط جديد للدعوة. يرجى استخدام أحدث رابط.",
                "This invitation was replaced by a newer link.",
            )
        raise ValidationAppError("رابط الدعوة غير صالح.", "Invalid invitation token.")

    user.password_hash = hash_password(password)
    user.is_active = True

    db.execute(
        update(UserInvitation)
        .where(
            UserInvitation.user_id == user.id,
            UserInvitation.id != invitation.id,
            UserInvitation.status == InvitationStatus.PENDING.value,
        )
        .values(
            status=InvitationStatus.SUPERSEDED.value,
            revoked_at=_now(),
            updated_at=_now(),
            version=UserInvitation.version + 1,
        )
    )

    auth_service.revoke_all_for_user(
        db, user.id, actor_id=user.id, reason="invitation_accepted"
    )

    _audit(
        db,
        user.id,
        "invitation_accepted",
        invitation.id,
        {
            "organization_id": org.id,
            "target_user_id": user.id,
        },
        request=request,
    )

    return user
