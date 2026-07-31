"""Thin REST wrapper around Google's OAuth2, Analytics Admin and Analytics Data
APIs — deliberately hand-rolled over the official SDKs (see plan rationale):
this codebase already hand-rolls JWT/refresh-session/HMAC primitives instead
of pulling in heavier frameworks, and a plain HTTP layer is far easier to
monkeypatch in tests than an SDK's discovery-document client.

Every function takes explicit arguments (no hidden client/session state) so
callers — and tests — can substitute them individually. All non-2xx responses
raise one ``GoogleApiError`` and let the caller decide how to map it; nothing
here logs a token or secret.

Uses ``httpx2`` (imported as ``httpx``), not ``httpx``: plain ``httpx`` is
unavailable on this stack — see requirements.txt and starlette's own
TestClient, which needed the same swap.
"""

from __future__ import annotations

import time
from typing import Any
from urllib.parse import urlencode

import httpx2 as httpx

from app.core.config import settings

GA4_OAUTH_SCOPES = (
    "openid",
    "email",
    "https://www.googleapis.com/auth/analytics.readonly",
)

_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_URL = "https://oauth2.googleapis.com/token"
_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"
_ADMIN_BASE = "https://analyticsadmin.googleapis.com/v1beta"
_DATA_BASE = "https://analyticsdata.googleapis.com/v1beta"

_TIMEOUT = httpx.Timeout(15.0)
_ACCOUNT_SUMMARIES_PAGE_CAP = 10  # safety cap: at most this many pages fetched
_MAX_RETRIES = 3
_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class GoogleApiError(Exception):
    """Raised for any non-2xx response from a Google endpoint."""

    def __init__(self, status_code: int, payload: Any = None) -> None:
        self.status_code = status_code
        self.payload = payload if payload is not None else {}
        super().__init__(f"Google API error (status={status_code})")

    @property
    def error_code(self) -> str | None:
        """Best-effort short error code, e.g. ``invalid_grant`` for OAuth
        errors or a gRPC-style status for Admin/Data API errors."""
        if isinstance(self.payload, dict):
            err = self.payload.get("error")
            if isinstance(err, str):
                return err
            if isinstance(err, dict):
                return err.get("status") or err.get("code")
        return None


def _raise_for_status(response: httpx.Response) -> None:
    if response.is_success:
        return
    try:
        payload = response.json()
    except Exception:
        payload = response.text
    raise GoogleApiError(response.status_code, payload)


def _request(method: str, url: str, **kwargs: Any) -> httpx.Response:
    """Bounded retry/backoff for quota throttling and transient Google errors."""
    response: httpx.Response | None = None
    for attempt in range(_MAX_RETRIES):
        try:
            with httpx.Client(timeout=_TIMEOUT) as client:
                response = client.request(method, url, **kwargs)
        except httpx.RequestError as exc:
            if attempt == _MAX_RETRIES - 1:
                raise GoogleApiError(503, {"error": "google_unavailable"}) from exc
            time.sleep(0.25 * (2**attempt))
            continue
        if (
            response.status_code not in _RETRYABLE_STATUS_CODES
            or attempt == _MAX_RETRIES - 1
        ):
            _raise_for_status(response)
            return response
        retry_after = response.headers.get("Retry-After")
        try:
            delay = min(float(retry_after), 2.0) if retry_after else 0.25 * (2**attempt)
        except ValueError:
            delay = 0.25 * (2**attempt)
        time.sleep(delay)
    raise GoogleApiError(503, {"error": "google_unavailable"})


def build_authorize_url(state: str) -> str:
    params = {
        "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(GA4_OAUTH_SCOPES),
        "access_type": "offline",
        "include_granted_scopes": "true",
        # Always show the consent screen so a refresh_token is issued even if
        # this Google account previously granted (and later revoked) access.
        "prompt": "consent",
        "state": state,
    }
    return f"{_AUTHORIZE_URL}?{urlencode(params)}"


def exchange_code(code: str) -> dict[str, Any]:
    """Authorization-code exchange. Returns Google's raw token payload
    (``access_token``, ``refresh_token``, ``expires_in``, ...)."""
    response = _request(
        "POST",
        _TOKEN_URL,
        data={
            "code": code,
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
            "redirect_uri": settings.GOOGLE_OAUTH_REDIRECT_URI,
            "grant_type": "authorization_code",
        },
    )
    return response.json()


def refresh_access_token(refresh_token: str) -> dict[str, Any]:
    """Mints a new access token from a stored refresh token. Returns
    ``access_token``/``expires_in`` (Google does not re-issue a refresh
    token here)."""
    response = _request(
        "POST",
        _TOKEN_URL,
        data={
            "refresh_token": refresh_token,
            "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
            "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
            "grant_type": "refresh_token",
        },
    )
    return response.json()


def revoke_token(token: str) -> None:
    """Best-effort revoke at Google. Never raises — disconnect must succeed
    locally even if Google is unreachable or the token is already invalid."""
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            client.post(_REVOKE_URL, data={"token": token})
    except Exception:
        pass


def fetch_userinfo(access_token: str) -> dict[str, Any]:
    response = _request(
        "GET",
        _USERINFO_URL,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    return response.json()


def list_account_summaries(access_token: str) -> list[dict[str, Any]]:
    """Flattened list of ``{account, propertySummaries: [...]}`` across all
    pages (capped — a single Google account with more than a few thousand
    GA4 properties is not a realistic case for this integration)."""
    summaries: list[dict[str, Any]] = []
    page_token: str | None = None
    for _ in range(_ACCOUNT_SUMMARIES_PAGE_CAP):
        params: dict[str, Any] = {"pageSize": 200}
        if page_token:
            params["pageToken"] = page_token
        response = _request(
            "GET",
            f"{_ADMIN_BASE}/accountSummaries",
            params=params,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        body = response.json()
        summaries.extend(body.get("accountSummaries", []))
        page_token = body.get("nextPageToken")
        if not page_token:
            break
    return summaries


def get_data_streams(access_token: str, property_id: str) -> list[dict[str, Any]]:
    """Web data streams for one property, used only to read
    ``webStreamData.defaultUri`` (the site's domain) for property matching."""
    response = _request(
        "GET",
        f"{_ADMIN_BASE}/properties/{property_id}/dataStreams",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    return response.json().get("dataStreams", [])


def run_report(access_token: str, property_id: str, body: dict[str, Any]) -> dict[str, Any]:
    response = _request(
        "POST",
        f"{_DATA_BASE}/properties/{property_id}:runReport",
        json=body,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    return response.json()


def run_realtime_report(access_token: str, property_id: str, body: dict[str, Any]) -> dict[str, Any]:
    response = _request(
        "POST",
        f"{_DATA_BASE}/properties/{property_id}:runRealtimeReport",
        json=body,
        headers={"Authorization": f"Bearer {access_token}"},
    )
    return response.json()
