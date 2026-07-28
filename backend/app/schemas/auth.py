from __future__ import annotations

from pydantic import BaseModel


class LoginRequest(BaseModel):
    # `str` (not EmailStr) so login accepts any stored identifier, including
    # reserved-TLD dev addresses like admin@bosla.local.
    email: str
    password: str


class AccessTokenResponse(BaseModel):
    """Access token only — the refresh token travels exclusively in an
    HttpOnly cookie and never appears in a response body."""

    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: str
    is_active: bool

    model_config = {"from_attributes": True}
