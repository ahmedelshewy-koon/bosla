"""Refresh-session management: rotation, replay detection, revocation.

Raw refresh tokens are opaque 384-bit random values handed to the browser only
inside an HttpOnly cookie. The database stores an HMAC-SHA256 hash (peppered
with ``SECRET_KEY``), so a database leak alone cannot forge a usable token.

Rotation chain: every successful refresh revokes the presented session and
creates a replacement in the same *family*. Presenting a token that was
already rotated (``revoked_at`` set) is replay — the whole family is revoked
and the caller is rejected.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core import metrics
from app.core.audit_taxonomy import AuditEventType, AuditResult
from app.core.config import settings
from app.core.exceptions import AuthError
from app.models.refresh_session import RefreshSession
from app.models.user import User
from app.services.audit_service import AuditService

_INVALID = (
    "انتهت صلاحية الجلسة. يرجى تسجيل الدخول مجددًا.",
    "Session expired. Please sign in again.",
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def hash_token(raw: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), raw.encode(), hashlib.sha256).hexdigest()


def _audit(
    db: Session, user_id: int | None, event_type: str,
    meta: dict | None = None, *, result: AuditResult = AuditResult.SUCCESS,
) -> None:
    # Never put token material in the audit trail — ids and context only.
    AuditService.record(
        db, event_type=event_type, actor_id=user_id, target_user_id=user_id,
        entity_type="auth", entity_id=user_id, result=result, metadata=meta or {},
    )


def issue_session(
    db: Session,
    user: User,
    *,
    family_id: str | None = None,
    ip: str | None = None,
    user_agent: str | None = None,
) -> tuple[str, RefreshSession]:
    """Create a new refresh session; returns (raw_token, session row)."""
    raw = secrets.token_urlsafe(48)
    session = RefreshSession(
        user_id=user.id,
        family_id=family_id or str(uuid.uuid4()),
        token_hash=hash_token(raw),
        created_at=_now(),
        expires_at=_now() + timedelta(minutes=settings.REFRESH_TOKEN_EXPIRE_MINUTES),
        ip=ip,
        user_agent=(user_agent or "")[:256] or None,
    )
    db.add(session)
    db.flush()
    return raw, session


def _aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; normalize to UTC-aware for comparison."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def rotate(
    db: Session,
    raw_token: str,
    *,
    ip: str | None = None,
    user_agent: str | None = None,
) -> tuple[str, RefreshSession, User]:
    """Validate + rotate a refresh token. Returns (new_raw, new_session, user)."""
    session = db.execute(
        select(RefreshSession).where(RefreshSession.token_hash == hash_token(raw_token))
    ).scalar_one_or_none()
    if session is None:
        raise AuthError(*_INVALID)

    if session.revoked_at is not None:
        # Replay: this token was already rotated or revoked. Kill the family.
        revoke_family(db, session.family_id)
        _audit(db, session.user_id, AuditEventType.REFRESH_FAILED.value,
               {"reason": "replay", "family_id": session.family_id, "session_id": session.id},
               result=AuditResult.BLOCKED)
        metrics.record_refresh_replay()
        db.commit()
        raise AuthError(*_INVALID)

    if _aware(session.expires_at) <= _now():
        session.revoked_at = _now()
        db.commit()
        raise AuthError(*_INVALID)

    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        revoke_family(db, session.family_id)
        db.commit()
        raise AuthError(*_INVALID)

    session.revoked_at = _now()
    session.last_used_at = _now()
    new_raw, new_session = issue_session(
        db, user, family_id=session.family_id, ip=ip, user_agent=user_agent
    )
    session.replaced_by_id = new_session.id
    db.commit()
    return new_raw, new_session, user


def revoke_by_raw_token(db: Session, raw_token: str) -> None:
    """Logout: revoke the session belonging to this cookie value (if any)."""
    session = db.execute(
        select(RefreshSession).where(RefreshSession.token_hash == hash_token(raw_token))
    ).scalar_one_or_none()
    if session is not None and session.revoked_at is None:
        session.revoked_at = _now()
        _audit(db, session.user_id, AuditEventType.LOGOUT.value, {"session_id": session.id})
    db.commit()


def revoke_family(db: Session, family_id: str) -> int:
    result = db.execute(
        update(RefreshSession)
        .where(RefreshSession.family_id == family_id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    return result.rowcount or 0


def revoke_all_for_user(db: Session, user_id: int, *, actor_id: int | None = None,
                        reason: str = "revoke_all") -> int:
    result = db.execute(
        update(RefreshSession)
        .where(RefreshSession.user_id == user_id, RefreshSession.revoked_at.is_(None))
        .values(revoked_at=_now())
    )
    count = result.rowcount or 0
    AuditService.record(
        db, event_type=AuditEventType.SESSION_REVOKED.value,
        actor_id=actor_id if actor_id is not None else user_id, target_user_id=user_id,
        entity_type="auth", entity_id=user_id, result=AuditResult.SUCCESS,
        metadata={"reason": reason, "revoked": count},
    )
    db.commit()
    return count


def list_sessions(db: Session, user_id: int) -> list[dict]:
    """Safe session metadata (no hashes) for admin/user visibility."""
    rows = db.execute(
        select(RefreshSession)
        .where(RefreshSession.user_id == user_id)
        .order_by(RefreshSession.created_at.desc())
        .limit(50)
    ).scalars().all()
    return [
        {
            "id": s.id,
            "family_id": s.family_id,
            "created_at": s.created_at.isoformat(),
            "expires_at": s.expires_at.isoformat(),
            "revoked_at": s.revoked_at.isoformat() if s.revoked_at else None,
            "last_used_at": s.last_used_at.isoformat() if s.last_used_at else None,
            "ip": s.ip,
            "user_agent": s.user_agent,
            "active": s.revoked_at is None and _aware(s.expires_at) > _now(),
        }
        for s in rows
    ]


def cleanup_expired(db: Session, *, keep_days: int = 30) -> int:
    """Delete sessions expired/revoked for longer than ``keep_days``."""
    cutoff = _now() - timedelta(days=keep_days)
    result = db.execute(
        delete(RefreshSession).where(
            (RefreshSession.expires_at < cutoff)
            | (RefreshSession.revoked_at.is_not(None) & (RefreshSession.revoked_at < cutoff))
        )
    )
    db.commit()
    return result.rowcount or 0
