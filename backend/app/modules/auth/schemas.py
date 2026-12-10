import re

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    email: EmailStr
    password: str
    workspace_name: str = Field(min_length=1, max_length=200)

    @field_validator("password")
    @classmethod
    def strong_password(cls, v: str) -> str:
        # FR-M01-02: at least 8 characters with a letter and a digit
        if len(v) < 8 or not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
            raise ValueError("Password needs at least 8 characters, including a letter and a digit.")
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeOut(BaseModel):
    id: str
    name: str
    email: str
    role: str
    workspace_id: str
    workspace_name: str


def _strong(v: str) -> str:
    if len(v) < 8 or not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
        raise ValueError("Password needs at least 8 characters, including a letter and a digit.")
    return v


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=10)
    password: str

    _check = field_validator("password")(classmethod(lambda cls, v: _strong(v)))


class InviteIn(BaseModel):
    email: EmailStr


class AcceptInviteIn(BaseModel):
    token: str = Field(min_length=10)
    name: str = Field(min_length=1, max_length=120)
    password: str

    _check = field_validator("password")(classmethod(lambda cls, v: _strong(v)))


class MemberOut(BaseModel):
    id: str
    name: str
    email: str
    role: str


class InviteOut(BaseModel):
    id: str
    email: str
    expires_at: str
    link: str | None = None  # returned once, when the invite is created, so the admin can share it


class TeamOut(BaseModel):
    members: list[MemberOut]
    invites: list[InviteOut]


class ScoringSettings(BaseModel):
    hot_threshold: float = Field(ge=1, le=100)
    warm_threshold: float = Field(ge=0, le=99)
