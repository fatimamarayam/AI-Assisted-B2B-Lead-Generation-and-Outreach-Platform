"""Password hashing (bcrypt) and JWT tokens. NFR-SEC-01, FR-M01-03."""
from datetime import timedelta

import bcrypt
from jose import JWTError, jwt

from app.core.config import get_settings
from app.core.db import utcnow


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt(rounds=12)).decode()


def verify_password(password: str, hashed: str) -> bool:
    return bcrypt.checkpw(password.encode(), hashed.encode())


def create_access_token(user_id: str, workspace_id: str, role: str) -> str:
    s = get_settings()
    payload = {
        "sub": user_id,
        "ws": workspace_id,
        "role": role,
        "exp": utcnow() + timedelta(minutes=s.jwt_expire_minutes),
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_token(token: str) -> dict | None:
    s = get_settings()
    try:
        return jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
    except JWTError:
        return None
