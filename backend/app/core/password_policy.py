"""Shared password policy and validation logic."""

from __future__ import annotations

from app.core.exceptions import ValidationAppError

COMMON_PASSWORDS: set[str] = {
    "123456",
    "12345678",
    "123456789",
    "password",
    "password123",
    "admin123",
    "welcome123",
    "qwerty",
    "1234567",
    "bosla123",
}


def validate_password_strength(
    password: str,
    *,
    email: str | None = None,
    name: str | None = None,
) -> str:
    """Validate password against length, common dictionary, user identity, and bcrypt byte limits."""
    if not password or len(password) < 8:
        raise ValidationAppError(
            "كلمة المرور يجب أن تكون 8 أحرف على الأقل.",
            "Password must be at least 8 characters long.",
        )

    # Bcrypt truncation limit: 72 bytes in UTF-8 encoding
    if len(password.encode("utf-8")) > 72:
        raise ValidationAppError(
            "كلمة المرور طويلة جدًا (تتجاوز الحد الأقصى 72 بايت).",
            "Password is too long (exceeds 72-byte UTF-8 limit).",
        )

    pwd_lower = password.strip().lower()

    if pwd_lower in COMMON_PASSWORDS:
        raise ValidationAppError(
            "كلمة المرور هذه شائعة وسهلة التخمين. اختر كلمة مرور أقوى.",
            "This password is too common and easily guessed. Please choose a stronger password.",
        )

    if email:
        email_clean = email.strip().lower()
        email_prefix = email_clean.split("@")[0] if "@" in email_clean else email_clean
        if pwd_lower == email_clean or (len(email_prefix) >= 3 and pwd_lower == email_prefix):
            raise ValidationAppError(
                "كلمة المرور لا يمكن أن تطابق البريد الإلكتروني.",
                "Password cannot match your email address.",
            )

    if name:
        name_clean = name.strip().lower()
        if len(name_clean) >= 3 and (pwd_lower == name_clean or name_clean in pwd_lower):
            raise ValidationAppError(
                "كلمة المرور لا يمكن أن تحتل اسم المستخدم.",
                "Password cannot contain your name.",
            )

    return password
