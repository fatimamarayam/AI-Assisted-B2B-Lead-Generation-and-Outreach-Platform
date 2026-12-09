"""AuthService: register, login with lockout. FR-M01-01..04."""
from datetime import timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.db import utcnow
from app.core.errors import AppError
from app.core.security import create_access_token, hash_password, verify_password
from app.modules.auth.models import AppUser, Workspace
from app.modules.auth.schemas import LoginIn, RegisterIn


def register(db: Session, data: RegisterIn) -> str:
    email = data.email.lower()
    if db.scalar(select(AppUser).where(AppUser.email == email)):
        raise AppError(409, "EMAIL_TAKEN", "This email is already registered.", "Log in instead.")
    ws = Workspace(name=data.workspace_name)
    db.add(ws)
    db.flush()
    user = AppUser(workspace_id=ws.id, name=data.name, email=email,
                   password_hash=hash_password(data.password), role="admin")
    db.add(user)
    db.commit()
    return create_access_token(user.id, ws.id, user.role)


def login(db: Session, data: LoginIn) -> str:
    s = get_settings()
    user = db.scalar(select(AppUser).where(AppUser.email == data.email.lower()))
    bad = AppError(401, "INVALID_CREDENTIALS", "Email or password is wrong.")
    if not user:
        raise bad
    now = utcnow()
    locked = user.locked_until
    if locked and locked.tzinfo is None:  # SQLite returns naive datetimes
        locked = locked.replace(tzinfo=timezone.utc)
    if locked and locked > now:
        raise AppError(429, "ACCOUNT_LOCKED", "Too many failed attempts.",
                       f"Try again after {s.lockout_minutes} minutes.")
    if not verify_password(data.password, user.password_hash):
        user.failed_logins += 1
        if user.failed_logins >= s.max_failed_logins:
            user.locked_until = now + timedelta(minutes=s.lockout_minutes)
            user.failed_logins = 0
        db.commit()
        raise bad
    user.failed_logins = 0
    user.locked_until = None
    db.commit()
    return create_access_token(user.id, user.workspace_id, user.role)
