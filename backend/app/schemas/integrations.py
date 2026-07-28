"""Request/response schemas for the Integrations foundation (Phase 1)."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class IntegrationRow(BaseModel):
    """Safe, public projection of an integration's status — never secrets."""

    provider: str
    category: str
    implemented: bool
    status: str
    enabled: bool
    account_identifier: str | None
    last_tested_at: datetime | None
    last_success_at: datetime | None
    last_error: str | None
    updated_at: datetime | None
