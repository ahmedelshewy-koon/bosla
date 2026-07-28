"""Symmetric encryption for secrets we must store at rest (GA4 refresh tokens).

Uses Fernet (AES-128-CBC + HMAC-SHA256), keyed from ``GA4_TOKEN_ENCRYPTION_KEY``
when set, otherwise derived from ``SECRET_KEY`` — same posture as the refresh
session hashing in ``auth_service.py``: rotating the fallback key invalidates
the stored connection (a reconnect is then required), which is documented in
config.py rather than hidden.

``decrypt`` never raises: corrupt or foreign ciphertext (e.g. after a key
rotation) returns ``None`` so callers treat it as "needs reconnect", not a
crash.
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings


def _fernet() -> Fernet:
    # Recomputed per call (cheap) rather than cached, so a test or a runtime
    # key rotation is picked up immediately instead of reusing a stale key.
    key_material = settings.GA4_TOKEN_ENCRYPTION_KEY or settings.SECRET_KEY
    key = base64.urlsafe_b64encode(hashlib.sha256(key_material.encode("utf-8")).digest())
    return Fernet(key)


def encrypt(plaintext: str) -> str:
    return _fernet().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt(ciphertext: str) -> str | None:
    try:
        return _fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except (InvalidToken, ValueError):
        return None
