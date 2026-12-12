"""Encrypt secrets stored in the database (SMTP passwords, API keys). NFR-SEC-02."""
import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import DEFAULT_JWT_SECRET, get_settings


def _fernet(secret: str | None = None) -> Fernet:
    key = hashlib.sha256(("leadora-secrets:" + (secret or get_settings().jwt_secret)).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def encrypt(text: str) -> str:
    return _fernet().encrypt(text.encode()).decode() if text else ""


def decrypt(token: str) -> str:
    """Secrets saved while the old public default key was in use still open (then re-save them)."""
    if not token:
        return ""
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return _fernet(DEFAULT_JWT_SECRET).decrypt(token.encode()).decode()
