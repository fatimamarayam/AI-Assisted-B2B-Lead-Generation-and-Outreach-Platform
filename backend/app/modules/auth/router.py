from fastapi import APIRouter, Depends
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.db import get_db
from sqlalchemy import select

from app.core.db import utcnow
from app.core.deps import CurrentUser, current_user, require_admin
from app.core.errors import AppError, not_found
from app.modules.auth import service
from app.modules.auth.models import AccountToken, AppUser, Workspace
from app.modules.auth.schemas import (AcceptInviteIn, ForgotIn, InviteIn, InviteOut, LoginIn, MemberOut, MeOut,
                                      RegisterIn, ResetIn, ScoringSettings, TeamOut, TokenOut)

router = APIRouter(tags=["M01 Auth and Workspace"])


@router.post("/auth/register", response_model=TokenOut, status_code=201)
def register(data: RegisterIn, db: Session = Depends(get_db)):
    return TokenOut(access_token=service.register(db, data))


@router.post("/auth/login", response_model=TokenOut)
def login(data: LoginIn, db: Session = Depends(get_db)):
    return TokenOut(access_token=service.login(db, data))


@router.get("/me", response_model=MeOut)
def me(user: CurrentUser = Depends(current_user), db: Session = Depends(get_db)):
    u = db.get(AppUser, user.id)
    if not u:
        raise not_found("user")
    ws = db.get(Workspace, u.workspace_id)
    return MeOut(id=u.id, name=u.name, email=u.email, role=u.role,
                 workspace_id=ws.id, workspace_name=ws.name)


# ---------- password reset (FR-M01-06) ----------
@router.post("/auth/forgot-password", status_code=202)
def forgot_password(data: ForgotIn, db: Session = Depends(get_db)):
    service.forgot_password(db, data.email)
    return {"message": "If this email has an account, a reset link has been sent. It is valid for 30 minutes."}


@router.post("/auth/reset-password", response_model=TokenOut)
def reset_password(data: ResetIn, db: Session = Depends(get_db)):
    return TokenOut(access_token=service.reset_password(db, data.token, data.password))


# ---------- team and invites (FR-M01-05) ----------
def _invite_out(t: AccountToken, link: str | None = None) -> InviteOut:
    return InviteOut(id=t.id, email=t.email, expires_at=service._aware(t.expires_at).isoformat(), link=link)


@router.get("/team", response_model=TeamOut)
def team(db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    ws = user.workspace_id
    members = db.scalars(select(AppUser).where(AppUser.workspace_id == ws).order_by(AppUser.created_at))
    invites = db.scalars(select(AccountToken).where(AccountToken.workspace_id == ws, AccountToken.kind == "invite",
                                                    AccountToken.used_at.is_(None)))
    now = utcnow()
    return TeamOut(members=[MemberOut(id=m.id, name=m.name, email=m.email, role=m.role) for m in members],
                   invites=[_invite_out(t) for t in invites if service._aware(t.expires_at) > now])


@router.post("/team/invites", response_model=InviteOut, status_code=201)
def create_invite(data: InviteIn, db: Session = Depends(get_db), user: CurrentUser = Depends(require_admin)):
    t, link = service.invite(db, user.workspace_id, db.get(AppUser, user.id), data.email)
    return _invite_out(t, link)


@router.delete("/team/invites/{invite_id}", status_code=204)
def cancel_invite(invite_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(require_admin)):
    t = db.scalar(select(AccountToken).where(AccountToken.id == invite_id, AccountToken.kind == "invite",
                                             AccountToken.workspace_id == user.workspace_id))
    if not t:
        raise not_found("invite")
    db.delete(t)
    db.commit()


@router.post("/auth/accept-invite", response_model=TokenOut, status_code=201)
def accept_invite(data: AcceptInviteIn, db: Session = Depends(get_db)):
    return TokenOut(access_token=service.accept_invite(db, data.token, data.name, data.password))


# ---------- scoring thresholds (FR-M06-04) ----------
@router.get("/settings/scoring", response_model=ScoringSettings)
def get_scoring(db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    ws = db.get(Workspace, user.workspace_id)
    return ScoringSettings(hot_threshold=ws.hot_threshold or 75.0, warm_threshold=ws.warm_threshold or 50.0)


@router.put("/settings/scoring", response_model=ScoringSettings)
def put_scoring(data: ScoringSettings, db: Session = Depends(get_db), user: CurrentUser = Depends(require_admin)):
    if data.warm_threshold >= data.hot_threshold:
        from app.core.errors import AppError
        raise AppError(422, "BAD_THRESHOLDS", "The Warm threshold must be lower than the Hot threshold.")
    ws = db.get(Workspace, user.workspace_id)
    ws.hot_threshold, ws.warm_threshold = data.hot_threshold, data.warm_threshold
    db.commit()
    return data


# ---------- FR-M02-05: optional own LLM API key ----------
class LlmSettingsIn(BaseModel):
    provider: Literal["openai", "groq", "openrouter", "gemini"] | None = None  # None = local Ollama
    model: str = Field(default="", max_length=100)
    api_key: str | None = Field(default=None, max_length=300, description="Leave empty to keep the saved key.")


class LlmSettingsOut(BaseModel):
    provider: str | None
    model: str
    key_set: bool
    key_hint: str  # last 4 characters only; the key is never returned (FR-M02-05)
    providers: dict[str, str]


def _llm_out(ws) -> LlmSettingsOut:
    from app.core.crypto import decrypt
    from app.gateway.llm import PROVIDERS
    key = decrypt(ws.llm_api_key_enc) if ws.llm_api_key_enc else ""
    return LlmSettingsOut(provider=ws.llm_provider, model=ws.llm_model or "", key_set=bool(key),
                          key_hint=f"...{key[-4:]}" if len(key) >= 8 else "",
                          providers={k: v[1] for k, v in PROVIDERS.items()})


@router.get("/settings/llm", response_model=LlmSettingsOut)
def get_llm(db: Session = Depends(get_db), user: CurrentUser = Depends(require_admin)):
    return _llm_out(db.get(Workspace, user.workspace_id))


@router.put("/settings/llm", response_model=LlmSettingsOut)
def save_llm(data: LlmSettingsIn, db: Session = Depends(get_db), user: CurrentUser = Depends(require_admin)):
    from app.core.crypto import encrypt
    ws = db.get(Workspace, user.workspace_id)
    if data.provider is None:  # back to the local model: forget the key
        ws.llm_provider, ws.llm_model, ws.llm_api_key_enc = None, None, None
    else:
        key = (data.api_key or "").strip()
        if not key and not ws.llm_api_key_enc:
            raise AppError(422, "KEY_REQUIRED", "Enter the API key for this provider.", "Copy it from the provider's website.")
        ws.llm_provider, ws.llm_model = data.provider, data.model.strip() or None
        if key:
            ws.llm_api_key_enc = encrypt(key)
    db.commit()
    return _llm_out(ws)
