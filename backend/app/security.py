"""Encryption helpers for provider API keys."""

from __future__ import annotations

from cryptography.fernet import Fernet

from app.config import FERNET_KEY

_fernet = Fernet(FERNET_KEY)


def encrypt_secret(plain: str) -> str:
    if not plain:
        return ""
    return _fernet.encrypt(plain.encode()).decode()


def decrypt_secret(enc: str) -> str:
    if not enc:
        return ""
    try:
        return _fernet.decrypt(enc.encode()).decode()
    except Exception:
        return ""
