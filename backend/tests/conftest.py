from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi import Depends

from app.api.deps import get_current_user, get_request_store_context
from app.core.config import settings
from app.core.store_scope import reset_store_id, set_store_id
from app.main import app


@pytest.fixture(autouse=True)
def legacy_endpoint_store_context(request, monkeypatch):
    """Keep pre-Phase-2 endpoint tests focused on their original contracts.

    Phase 2 security tests opt into the real dependency with the
    ``phase2_store_context`` marker.
    """
    monkeypatch.setattr(settings, "GA4_TOKEN_ENCRYPTION_KEY", "test-only-ga4-key")
    monkeypatch.setattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(settings, "GOOGLE_OAUTH_CLIENT_SECRET", "test-client-secret")
    # Legacy connector tests explicitly exercise the implementation. Production
    # and normal development retain the secure default (disabled).
    monkeypatch.setattr(settings, "EXTERNAL_CONNECTORS_ENABLED", True)
    if request.node.get_closest_marker("phase2_store_context"):
        yield
        return

    async def override(user=Depends(get_current_user)):
        token = set_store_id(1)
        role = "admin" if user.role == "admin" else "viewer"
        try:
            yield SimpleNamespace(
                user=user,
                membership=SimpleNamespace(role=role, is_active=True),
                organization=SimpleNamespace(id=1, is_active=True),
                store=SimpleNamespace(id=1, organization_id=1, is_active=True),
            )
        finally:
            reset_store_id(token)

    previous = app.dependency_overrides.get(get_request_store_context)
    app.dependency_overrides[get_request_store_context] = override
    try:
        yield
    finally:
        if previous is None:
            app.dependency_overrides.pop(get_request_store_context, None)
        else:
            app.dependency_overrides[get_request_store_context] = previous
