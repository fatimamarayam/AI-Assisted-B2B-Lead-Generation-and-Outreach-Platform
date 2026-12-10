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


# ---------- FR-M01-05 invites and FR-M01-06 password reset ----------------------------------------------------
import hashlib  # noqa: E402
import logging  # noqa: E402
import secrets  # noqa: E402

from app.modules.auth.models import AccountToken  # noqa: E402

log = logging.getLogger("leadora.auth")


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt


def _new_token(db: Session, kind: str, workspace_id: str, email: str, minutes: int, user_id: str | None = None) -> str:
    token = secrets.token_urlsafe(32)
    db.add(AccountToken(kind=kind, token_hash=_hash(token), workspace_id=workspace_id, user_id=user_id,
                        email=email, expires_at=utcnow() + timedelta(minutes=minutes)))
    return token


def _valid(db: Session, kind: str, token: str) -> AccountToken:
    t = db.scalar(select(AccountToken).where(AccountToken.token_hash == _hash(token), AccountToken.kind == kind))
    if not t or t.used_at is not None or _aware(t.expires_at) < utcnow():
        raise AppError(400, "LINK_INVALID", "This link is invalid, expired or already used.",
                       "Ask for a new link." if kind == "reset" else "Ask your workspace admin for a new invite.")
    return t


def send_account_email(db: Session, workspace_id: str, to_email: str, subject: str, body: str) -> bool:
    """Send through the workspace's SMTP settings. Without SMTP settings (local demo) the link is written to
    the server log instead, so an administrator can pass it on."""
    from app.modules.campaigns.models import MailSettings
    from app.modules.campaigns.service import _smtp_sender
    ms = db.scalar(select(MailSettings).where(MailSettings.workspace_id == workspace_id))
    if ms:
        try:
            _smtp_sender(ms)(to_email, subject, body)
            return True
        except Exception as e:  # noqa: BLE001 - mail problems must not reveal anything to the caller
            log.warning("account email to %s failed: %s", to_email, e)
    log.warning("No SMTP for workspace %s. Email for %s:\n%s\n%s", workspace_id, to_email, subject, body)
    return False


def forgot_password(db: Session, email: str) -> None:
    """Always answers the same way, so nobody can find out which emails are registered."""
    s = get_settings()
    user = db.scalar(select(AppUser).where(AppUser.email == email.lower()))
    if not user:
        return
    token = _new_token(db, "reset", user.workspace_id, user.email, s.reset_minutes, user.id)
    db.commit()
    link = f"{s.frontend_base_url}/reset-password?token={token}"
    send_account_email(db, user.workspace_id, user.email, "Reset your Leadora password",
                       f"Hello {user.name},\n\nUse this link to choose a new password. It works once and expires in "
                       f"{s.reset_minutes} minutes:\n{link}\n\nIf you did not ask for this, ignore this email.")


def reset_password(db: Session, token: str, password: str) -> str:
    t = _valid(db, "reset", token)
    user = db.get(AppUser, t.user_id)
    if not user:
        raise AppError(400, "LINK_INVALID", "This link is invalid, expired or already used.")
    user.password_hash = hash_password(password)
    user.failed_logins = 0
    user.locked_until = None
    t.used_at = utcnow()
    db.commit()
    return create_access_token(user.id, user.workspace_id, user.role)


def invite(db: Session, workspace_id: str, inviter: AppUser, email: str) -> tuple[AccountToken, str]:
    s = get_settings()
    email = email.lower()
    if db.scalar(select(AppUser).where(AppUser.email == email)):
        raise AppError(409, "EMAIL_TAKEN", "This email already has a Leadora account.")
    token = _new_token(db, "invite", workspace_id, email, s.invite_days * 24 * 60)
    db.commit()
    t = db.scalar(select(AccountToken).where(AccountToken.token_hash == _hash(token)))
    link = f"{s.frontend_base_url}/accept-invite?token={token}"
    ws = db.get(Workspace, workspace_id)
    send_account_email(db, workspace_id, email, f"{inviter.name} invited you to Leadora",
                       f"Hello,\n\n{inviter.name} invited you to join the {ws.name} workspace on Leadora as a Sales User.\n"
                       f"Accept the invite (valid for {s.invite_days} days):\n{link}")
    return t, link


def accept_invite(db: Session, token: str, name: str, password: str) -> str:
    t = _valid(db, "invite", token)
    if db.scalar(select(AppUser).where(AppUser.email == t.email)):
        raise AppError(409, "EMAIL_TAKEN", "This email already has a Leadora account.", "Log in instead.")
    user = AppUser(workspace_id=t.workspace_id, name=name, email=t.email, password_hash=hash_password(password), role="sales")
    db.add(user)
    t.used_at = utcnow()
    db.commit()
    return create_access_token(user.id, user.workspace_id, user.role)
