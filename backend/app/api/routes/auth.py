from __future__ import annotations

import jwt
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import AuthError
from app.core.security import create_token, decode_token, verify_password
from app.database.session import get_db
from app.models.user import User
from app.schemas.auth import LoginRequest, RefreshRequest, TokenResponse, UserOut
from app.schemas.common import ok

router = APIRouter()


@router.post("/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.email == body.email)).scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise AuthError("البريد الإلكتروني أو كلمة المرور غير صحيحة.", "Invalid credentials.")
    if not user.is_active:
        raise AuthError("الحساب غير مفعل.", "Account is inactive.")
    tokens = TokenResponse(
        access_token=create_token(user.id, "access", {"role": user.role}),
        refresh_token=create_token(user.id, "refresh"),
    )
    return ok({"tokens": tokens.model_dump(), "user": UserOut.model_validate(user).model_dump()})


@router.post("/refresh")
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    try:
        payload = decode_token(body.refresh_token)
    except jwt.PyJWTError:
        raise AuthError("رمز التحديث غير صالح.", "Invalid refresh token.")
    if payload.get("type") != "refresh":
        raise AuthError("رمز التحديث غير صالح.", "Invalid refresh token.")
    user = db.get(User, int(payload["sub"]))
    if not user or not user.is_active:
        raise AuthError("الحساب غير موجود.", "User not found.")
    return ok({
        "access_token": create_token(user.id, "access", {"role": user.role}),
        "refresh_token": create_token(user.id, "refresh"),
        "token_type": "bearer",
    })


@router.post("/logout")
def logout(_: User = Depends(get_current_user)):
    # Stateless JWT: the client discards tokens. Endpoint kept for symmetry/audit.
    return ok({"message": "تم تسجيل الخروج."})


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return ok(UserOut.model_validate(user).model_dump())
