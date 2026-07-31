"""Public invitation endpoints: check token & accept activation."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationAppError
from app.core.rate_limit import ip_rate_limit
from app.database.session import get_db
from app.schemas.common import ok
from app.schemas.invitations import InvitationAcceptRequest, InvitationCheckResponse
from app.services import invitation_service

router = APIRouter()

_check_rate_limit = Depends(
    ip_rate_limit("invitation_check", "RATE_LIMIT_LOGIN_PER_MINUTE")
)
_accept_rate_limit = Depends(
    ip_rate_limit("invitation_accept", "RATE_LIMIT_LOGIN_PER_MINUTE")
)


@router.get("/{token}", dependencies=[_check_rate_limit])
def check_invitation(token: str, db: Session = Depends(get_db)):
    """Check if an invitation token is valid, active, and unexpired."""
    result = invitation_service.check_invitation(db, token)
    return ok(InvitationCheckResponse(**result).model_dump())


@router.post("/{token}/accept", dependencies=[_accept_rate_limit])
def accept_invitation(
    token: str,
    body: InvitationAcceptRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    """Set user password and activate account via invitation token."""
    if body.password_confirmation is not None and body.password != body.password_confirmation:
        raise ValidationAppError(
            "كلمتا المرور غير متطابقتين.", "Passwords do not match."
        )

    user = invitation_service.accept_invitation(db, token, body.password, request=request)
    db.commit()

    return ok({
        "activated": True,
        "email": user.email,
        "message_ar": "تم تفعيل حسابك بنجاح. يمكنك الآن تسجيل الدخول.",
        "message_en": "Your account has been successfully activated. You can now sign in.",
    })
