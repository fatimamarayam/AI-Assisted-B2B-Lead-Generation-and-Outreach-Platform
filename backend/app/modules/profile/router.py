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


# ---------- FR-M02-02: pre-fill from the seller's own website ----------
class PrefillIn(BaseModel):
    website: str = Field(min_length=3, max_length=300)


def get_prefill_tools():  # overridden in tests
    from app.modules.profile.prefill import default_fetch, default_llm
    return default_fetch, default_llm


@router.post("/profile/prefill")
def prefill_profile(data: PrefillIn, user: CurrentUser = Depends(require_admin), tools=Depends(get_prefill_tools)):
    from app.core.errors import AppError
    from app.gateway.llm import use_workspace_llm
    from app.modules.profile.prefill import suggest_profile
    fetch, llm = tools
    try:
        with use_workspace_llm(user.workspace_id):
            return suggest_profile(data.website, fetch, llm)
    except AppError:
        raise
    except Exception as e:
        raise AppError(503, "PREFILL_FAILED", f"Could not read the website with AI: {str(e)[:200]}",
                       "Check that the AI model is running, or fill the profile by hand.")
