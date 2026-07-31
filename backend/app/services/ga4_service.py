"""GA4 OAuth reporting integration: connect/select-property/disconnect and the
access-token lifecycle every report endpoint depends on.

Security posture:
 - The Google refresh token is the only long-lived secret we hold. It is
   Fernet-encrypted at rest (``app.core.encryption``) and never appears in any
   response schema, log line, or audit entry.
 - Access tokens are short-lived and are **never persisted** — they live only
   in the in-process ``_token_cache`` for this worker and are re-minted from
   the encrypted refresh token on expiry (or after a restart).
 - The OAuth ``state`` parameter is CSRF protection: a random value is minted
   and its hash stored (mirrors ``auth_service``'s refresh-token hashing),
   consumed exactly once, and rejected once expired (10 minutes).
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import encryption
from app.core.audit_taxonomy import AuditResult
from app.core.config import settings
from app.core.exceptions import ValidationAppError
from app.models.integration import Integration
from app.models.oauth_state import OAuthState
from app.core.store_scope import store_scope
from app.models.user import User
from app.schemas.ga4 import GA4PropertyOption, GA4StatusOut, GA4TestResult
from app.services import google_oauth_client
from app.services.audit_service import AuditService
from app.services.google_oauth_client import GoogleApiError

_STATE_TTL = timedelta(minutes=10)
_ACCESS_TOKEN_SAFETY_BUFFER = timedelta(seconds=60)
_MAX_DATA_STREAM_LOOKUPS = 25  # cap dataStreams calls while listing properties

# In-process only — never persisted, never logged. Keyed by integration id.
_token_cache: dict[int, tuple[str, datetime]] = {}

_NOT_CONNECTED = (
    "لم يتم ربط حساب Google Analytics 4 بعد.",
    "Google Analytics 4 is not connected yet.",
)
_PROPERTY_NOT_SELECTED = (
    "يجب اختيار خاصية GA4 أولًا.",
    "A GA4 property must be selected first.",
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    """SQLite returns naive datetimes; normalize to UTC-aware for comparison."""
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _hash_state(raw: str) -> str:
    return hmac.new(settings.SECRET_KEY.encode(), raw.encode(), hashlib.sha256).hexdigest()


def _redirect_uri_hash() -> str:
    return hashlib.sha256(settings.GOOGLE_OAUTH_REDIRECT_URI.encode()).hexdigest()


def _validate_oauth_configuration() -> None:
    redirect = urlparse(settings.GOOGLE_OAUTH_REDIRECT_URI)
    localhost = redirect.hostname in {"localhost", "127.0.0.1"}
    valid_scheme = redirect.scheme == "https" or (
        redirect.scheme == "http" and localhost
    )
    if (
        not settings.GOOGLE_OAUTH_CLIENT_ID
        or not settings.GOOGLE_OAUTH_CLIENT_SECRET
        or not settings.GA4_TOKEN_ENCRYPTION_KEY
        or settings.GA4_TOKEN_ENCRYPTION_KEY == settings.SECRET_KEY
        or not valid_scheme
        or redirect.query
        or redirect.fragment
        or redirect.path != "/api/integrations/ga4/oauth/callback"
    ):
        raise ValidationAppError(
            "إعدادات ربط Google غير مكتملة أو غير آمنة.",
            "Google OAuth is not securely configured.",
            code="GA4_NOT_CONFIGURED",
        )


def _audit(
    db: Session,
    *,
    actor_user_id: int | None,
    action: str,
    entity_id: int | None,
    store_id: int,
    metadata: dict | None = None,
    result: AuditResult = AuditResult.SUCCESS,
) -> None:
    safe_metadata = {"store_id": store_id, **(metadata or {})}
    AuditService.record(
        db, event_type=action, actor_id=actor_user_id, store_id=store_id,
        entity_type="ga4_integration", entity_id=entity_id, result=result,
        metadata=safe_metadata,
    )


def clear_report_cache(store_id: int) -> None:
    from app.services import site_analytics_service

    site_analytics_service.clear_report_cache(store_id)


def _get_row(db: Session) -> Integration | None:
    return db.execute(select(Integration).where(Integration.provider == "ga4")).scalar_one_or_none()


# --------------------------------------------------------------------------- #
# CSRF state
# --------------------------------------------------------------------------- #
def create_state(db: Session, user: User) -> str:
    raw = secrets.token_urlsafe(32)
    db.add(OAuthState(
        provider="ga4",
        state_hash=_hash_state(raw),
        redirect_uri_hash=_redirect_uri_hash(),
        created_by=user.id,
        created_at=_now(),
        expires_at=_now() + _STATE_TTL,
    ))
    db.flush()
    state = db.execute(
        select(OAuthState).where(OAuthState.state_hash == _hash_state(raw))
    ).scalar_one()
    _audit(
        db,
        actor_user_id=user.id,
        action="ga4.oauth_started",
        entity_id=None,
        store_id=state.store_id,
    )
    db.commit()
    return raw


def consume_state(db: Session, raw_state: str) -> tuple[int, int | None]:
    row = db.execute(
        select(OAuthState).where(
            OAuthState.provider == "ga4", OAuthState.state_hash == _hash_state(raw_state)
        )
    ).scalar_one_or_none()
    if row is None or row.consumed_at is not None:
        raise ValidationAppError(
            "رابط الربط غير صالح أو تم استخدامه مسبقًا.",
            "Invalid or already-used authorization link.",
            code="GA4_INVALID_STATE",
        )
    if _aware(row.expires_at) <= _now():
        raise ValidationAppError(
            "انتهت صلاحية طلب الربط. حاول مجددًا.",
            "The authorization request expired. Please try again.",
            code="GA4_STATE_EXPIRED",
        )
    if not hmac.compare_digest(row.redirect_uri_hash, _redirect_uri_hash()):
        raise ValidationAppError(
            "عنوان إعادة توجيه Google لا يطابق طلب الربط.",
            "The Google redirect URI does not match the authorization request.",
            code="GA4_REDIRECT_URI_MISMATCH",
        )
    row.consumed_at = _now()
    db.commit()
    return row.store_id, row.created_by


# --------------------------------------------------------------------------- #
# Access-token lifecycle (never persisted)
# --------------------------------------------------------------------------- #
def _mark_needs_reconnect(db: Session, row: Integration, reason: str) -> None:
    row.encrypted_refresh_token = None
    row.status = "needs_setup"
    row.last_error = reason
    db.commit()
    _token_cache.pop(row.id, None)
    clear_report_cache(row.store_id)


def get_access_token(db: Session, row: Integration) -> str:
    cached = _token_cache.get(row.id)
    if cached and cached[1] > _now():
        return cached[0]

    if not row.encrypted_refresh_token:
        raise ValidationAppError(*_NOT_CONNECTED, code="GA4_NOT_CONNECTED")

    refresh_token = encryption.decrypt(row.encrypted_refresh_token)
    if refresh_token is None:
        _mark_needs_reconnect(db, row, "decrypt_failed")
        raise ValidationAppError(*_NOT_CONNECTED, code="GA4_NOT_CONNECTED")

    try:
        payload = google_oauth_client.refresh_access_token(refresh_token)
    except GoogleApiError as exc:
        if exc.error_code in ("invalid_grant", "unauthorized_client", "invalid_client"):
            _mark_needs_reconnect(db, row, "refresh_failed")
        raise ValidationAppError(
            "تعذر تجديد الاتصال بحساب Google. يرجى إعادة الربط.",
            "Could not renew the Google connection. Please reconnect.",
            code="GA4_REFRESH_FAILED",
        ) from exc

    access_token = payload["access_token"]
    expires_in = int(payload.get("expires_in", 3600))
    expires_at = _now() + timedelta(seconds=expires_in) - _ACCESS_TOKEN_SAFETY_BUFFER
    _token_cache[row.id] = (access_token, expires_at)
    return access_token


# --------------------------------------------------------------------------- #
# Status / connect / property selection / disconnect
# --------------------------------------------------------------------------- #
def get_status(db: Session) -> GA4StatusOut:
    row = _get_row(db)
    if row is None:
        return GA4StatusOut(
            status="not_connected", enabled=False, google_subject_id=None,
            google_account_email=None, ga4_account_id=None, ga4_property_id=None,
            ga4_property_name=None, site_domain=None,
            last_tested_at=None, last_success_at=None, last_sync_at=None,
            last_error=None, updated_at=None,
        )
    return GA4StatusOut(
        status=row.status, enabled=row.enabled, google_subject_id=row.google_subject_id,
        google_account_email=row.google_account_email,
        ga4_account_id=row.ga4_account_id, ga4_property_id=row.ga4_property_id,
        ga4_property_name=row.ga4_property_name,
        site_domain=row.site_domain, last_tested_at=row.last_tested_at,
        last_success_at=row.last_success_at, last_sync_at=row.last_sync_at,
        last_error=row.last_error, updated_at=row.updated_at,
    )


def start_oauth(db: Session, user: User) -> str:
    _validate_oauth_configuration()
    raw_state = create_state(db, user)
    return google_oauth_client.build_authorize_url(raw_state)


def handle_callback(db: Session, code: str, raw_state: str) -> None:
    store_id, actor_user_id = consume_state(db, raw_state)
    with store_scope(store_id):
        _complete_callback(db, code, actor_user_id)


def _complete_callback(
    db: Session, code: str, actor_user_id: int | None
) -> None:
    _validate_oauth_configuration()
    try:
        token_payload = google_oauth_client.exchange_code(code)
    except GoogleApiError as exc:
        raise ValidationAppError(
            "تعذر إتمام الربط مع Google.",
            "Could not complete the Google authorization.",
            code="GA4_OAUTH_EXCHANGE_FAILED",
        ) from exc

    refresh_token = token_payload.get("refresh_token")
    access_token = token_payload.get("access_token")
    if not refresh_token or not access_token:
        raise ValidationAppError(
            "لم يمنح Google صلاحية دائمة. أعد المحاولة والموافقة على الإذن.",
            "Google did not grant a persistent authorization. Please retry and approve access.",
            code="GA4_NO_REFRESH_TOKEN",
        )

    try:
        userinfo = google_oauth_client.fetch_userinfo(access_token)
    except GoogleApiError:
        userinfo = {}

    row = _get_row(db)
    if row is None:
        row = Integration(provider="ga4", display_name="Google Analytics 4")
        db.add(row)
    elif row.encrypted_refresh_token:
        previous_refresh_token = encryption.decrypt(row.encrypted_refresh_token)
        if previous_refresh_token:
            google_oauth_client.revoke_token(previous_refresh_token)

    row.encrypted_refresh_token = encryption.encrypt(refresh_token)
    row.google_subject_id = userinfo.get("sub") or userinfo.get("id")
    row.google_account_email = userinfo.get("email")
    row.status = "needs_property_selection"
    row.enabled = True
    row.last_error = None
    # A fresh connection must not silently keep a previous, unrelated property.
    row.ga4_account_id = None
    row.ga4_property_id = None
    row.ga4_property_name = None
    row.site_domain = None
    db.flush()
    _audit(
        db,
        actor_user_id=actor_user_id,
        action="integration_connected",
        entity_id=row.id,
        store_id=row.store_id,
    )
    db.commit()
    db.refresh(row)
    _token_cache.pop(row.id, None)
    clear_report_cache(row.store_id)


def _domain_matches(domain: str, target: str) -> bool:
    def norm(d: str) -> str:
        d = d.lower().strip()
        return d[4:] if d.startswith("www.") else d
    return norm(domain) == norm(target)


def _lookup_site_domain(access_token: str, property_id: str) -> str | None:
    try:
        streams = google_oauth_client.get_data_streams(access_token, property_id)
    except GoogleApiError:
        return None
    for stream in streams:
        web = stream.get("webStreamData") or {}
        default_uri = web.get("defaultUri")
        if default_uri:
            return urlparse(default_uri).netloc or default_uri
    return None


def list_properties(db: Session) -> list[GA4PropertyOption]:
    row = _get_row(db)
    if row is None or not row.encrypted_refresh_token:
        raise ValidationAppError(*_NOT_CONNECTED, code="GA4_NOT_CONNECTED")

    access_token = get_access_token(db, row)
    try:
        summaries = google_oauth_client.list_account_summaries(access_token)
    except GoogleApiError as exc:
        raise ValidationAppError(
            "تعذر جلب حسابات Google Analytics.",
            "Could not fetch Google Analytics accounts.",
            code="GA4_LIST_PROPERTIES_FAILED",
        ) from exc

    options: list[GA4PropertyOption] = []
    lookups = 0
    for summary in summaries:
        account_id = str(summary.get("account", "")).rsplit("/", 1)[-1]
        account_name = summary.get("displayName") or account_id
        for prop in summary.get("propertySummaries", []):
            property_id = str(prop.get("property", "")).rsplit("/", 1)[-1]
            site_domain = None
            if lookups < _MAX_DATA_STREAM_LOOKUPS:
                site_domain = _lookup_site_domain(access_token, property_id)
                lookups += 1
            options.append(GA4PropertyOption(
                account_id=account_id,
                account_name=account_name,
                property_id=property_id,
                property_name=prop.get("displayName") or property_id,
                site_domain=site_domain,
                suggested=bool(site_domain and _domain_matches(site_domain, settings.ISH7AN_GA4_DOMAIN)),
            ))
    return options


def select_property(
    db: Session,
    account_id: str,
    property_id: str,
    actor_user_id: int | None = None,
) -> GA4StatusOut:
    # Re-validate against a fresh live list — never trust a client-supplied
    # domain/name, only an id pair that genuinely appears in the account.
    options = list_properties(db)
    match = next(
        (o for o in options if o.account_id == account_id and o.property_id == property_id), None
    )
    if match is None:
        raise ValidationAppError(
            "الخاصية المحددة غير موجودة ضمن حساب Google المرتبط.",
            "The selected property was not found in the connected Google account.",
            code="GA4_PROPERTY_NOT_FOUND",
        )

    row = _get_row(db)
    assert row is not None  # list_properties above already guarantees this
    row.ga4_account_id = match.account_id
    row.ga4_property_id = match.property_id
    row.ga4_property_name = match.property_name
    row.site_domain = match.site_domain
    row.status = "connected"
    row.last_sync_at = None
    row.last_error = None
    _audit(
        db,
        actor_user_id=actor_user_id,
        action="setting_changed",
        entity_id=row.id,
        store_id=row.store_id,
        metadata={
            "account_id": match.account_id,
            "property_id": match.property_id,
        },
    )
    db.commit()
    db.refresh(row)
    clear_report_cache(row.store_id)
    return get_status(db)


def require_connected_property(db: Session) -> Integration:
    row = _get_row(db)
    if row is None or not row.encrypted_refresh_token:
        raise ValidationAppError(*_NOT_CONNECTED, code="GA4_NOT_CONNECTED")
    if not row.ga4_property_id:
        raise ValidationAppError(*_PROPERTY_NOT_SELECTED, code="GA4_PROPERTY_NOT_SELECTED")
    return row


def test_connection(
    db: Session, actor_user_id: int | None = None
) -> GA4TestResult:
    row = require_connected_property(db)
    now = _now()
    access_token = get_access_token(db, row)
    try:
        google_oauth_client.run_realtime_report(
            access_token, row.ga4_property_id, {"metrics": [{"name": "activeUsers"}]}
        )
    except GoogleApiError as exc:
        row.last_tested_at = now
        row.last_error = f"google_api_error:{exc.status_code}"
        _audit(
            db,
            actor_user_id=actor_user_id,
            action="integration_tested",
            entity_id=row.id,
            store_id=row.store_id,
            result=AuditResult.FAILURE,
            metadata={"status_code": exc.status_code},
        )
        db.commit()
        return GA4TestResult(ok=False, status=row.status, tested_at=now, message_code="connection_failed")

    row.last_tested_at = now
    row.last_success_at = now
    row.last_sync_at = now
    row.last_error = None
    _audit(
        db,
        actor_user_id=actor_user_id,
        action="integration_tested",
        entity_id=row.id,
        store_id=row.store_id,
    )
    db.commit()
    return GA4TestResult(ok=True, status=row.status, tested_at=now, message_code="connection_ok")


def disconnect(
    db: Session, actor_user_id: int | None = None
) -> GA4StatusOut:
    row = _get_row(db)
    if row is None:
        return get_status(db)  # idempotent: nothing configured means already disconnected

    if row.encrypted_refresh_token:
        refresh_token = encryption.decrypt(row.encrypted_refresh_token)
        if refresh_token:
            google_oauth_client.revoke_token(refresh_token)

    row.encrypted_refresh_token = None
    row.google_subject_id = None
    row.google_account_email = None
    row.ga4_account_id = None
    row.ga4_property_id = None
    row.ga4_property_name = None
    row.site_domain = None
    row.enabled = False
    row.status = "not_connected"
    row.last_error = None
    _audit(
        db,
        actor_user_id=actor_user_id,
        action="integration_disconnected",
        entity_id=row.id,
        store_id=row.store_id,
    )
    db.commit()
    _token_cache.pop(row.id, None)
    clear_report_cache(row.store_id)
    return get_status(db)
