"""Request schemas for admin user management (Track G)."""

from __future__ import annotations

from pydantic import BaseModel


class UserCreateRequest(BaseModel):
    name: str
    email: str
    role: str
    password: str
    is_active: bool = True


class UserUpdateRequest(BaseModel):
    name: str | None = None
    email: str | None = None
    role: str | None = None
    is_active: bool | None = None


class PasswordResetRequest(BaseModel):
    password: str
