from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import CurrentUser, current_user, require_admin
from app.modules.profile.models import BusinessProfile

router = APIRouter(tags=["M02 Business Profile"])


class ProofPoint(BaseModel):
    title: str
    industry: str = ""
    result: str = ""


class ProfileIn(BaseModel):
    company_name: str = Field(min_length=1, max_length=200)
    website: str = ""
    industry: str = ""
    headquarters: str = ""
    services: list[str] = Field(default_factory=list)
    value_proposition: str = ""
    differentiators: list[str] = Field(default_factory=list)
    proof_points: list[ProofPoint] = Field(default_factory=list, max_length=10)
    tone: Literal["formal", "friendly", "consultative"] = "consultative"
    max_words: int = Field(default=150, ge=50, le=250)
    sender_name: str = ""
    signature: str = ""


class ProfileOut(ProfileIn):
    model_config = ConfigDict(from_attributes=True)
    company_name: str = ""


def get_profile(db: Session, workspace_id: str) -> BusinessProfile | None:
    return db.scalar(select(BusinessProfile).where(BusinessProfile.workspace_id == workspace_id))


@router.get("/profile", response_model=ProfileOut)
def read_profile(db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    return get_profile(db, user.workspace_id) or ProfileOut()


@router.put("/profile", response_model=ProfileOut)
def save_profile(data: ProfileIn, db: Session = Depends(get_db), user: CurrentUser = Depends(require_admin)):
    p = get_profile(db, user.workspace_id) or BusinessProfile(workspace_id=user.workspace_id)
    for k, v in data.model_dump().items():
        setattr(p, k, v)
    db.add(p)
    db.commit()
    db.refresh(p)
    return p
