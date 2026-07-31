"""Pydantic schemas for invitation endpoints."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class InvitationCheckResponse(BaseModel):
    is_valid: bool = Field(..., description="Whether token is valid and active for activation")
    email: str | None = None
    user_name: str | None = None
    organization_name: str | None = None
    expires_at: str | None = None
    reason: str | None = None
    message_ar: str | None = None
    message_en: str | None = None

    model_config = ConfigDict(frozen=True)


class InvitationAcceptRequest(BaseModel):
    password: str = Field(..., min_length=8, description="User chosen password")
    password_confirmation: str | None = Field(
        default=None, description="Optional password confirmation"
    )


class InvitationActionResponse(BaseModel):
    invitation_id: int
    status: str
    activation_link: str | None = Field(
        default=None, description="Single-use activation link returned ONCE upon creation/resend"
    )
