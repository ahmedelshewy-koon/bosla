from __future__ import annotations

from pydantic import BaseModel


class LoginRequest(BaseModel):
    # `str` (not EmailStr) so login accepts any stored identifier, including
    # reserved-TLD dev addresses like admin@namaa.local.
    email: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: str
    is_active: bool

    model_config = {"from_attributes": True}
