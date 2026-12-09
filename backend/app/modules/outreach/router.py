from datetime import datetime
from typing import Literal

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.outreach.graph import OutreachTools, default_tools
from app.core.db import get_db
from app.core.deps import CurrentUser, current_user
from app.core.errors import AppError, not_found
from app.modules.leads.models import Company
from app.modules.outreach import service
from app.modules.outreach.models import EmailDraft
from app.modules.profile.router import get_profile
from app.modules.research.models import Job
from app.modules.research.router import JobOut

router = APIRouter(tags=["M07 Outreach Generation and Review"])

Tone = Literal["formal", "friendly", "consultative"]


def get_outreach_tools() -> OutreachTools:  # overridden in tests
    return default_tools()


class DraftsIn(BaseModel):
    lead_ids: list[str] = Field(min_length=1, max_length=50)
    tone: Tone | None = None
    campaign_id: str | None = None


class DraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    company_id: str
    campaign_id: str | None
    version: int
    subject: str
    body: str
    tone: str
    needs: list
    facts_used: list
    unsupported: list
    status: str
    approved_at: datetime | None
    reject_reason: str
    history: list
    error: str | None


class EditIn(BaseModel):
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1)


class RegenerateIn(BaseModel):
    tone: Tone | None = None
    instruction: str = Field(default="", max_length=500)


class RejectIn(BaseModel):
    reason: str = Field(default="", max_length=500)


def _draft(db: Session, user: CurrentUser, draft_id: str) -> EmailDraft:
    d = db.scalar(select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.workspace_id == user.workspace_id))
    if not d:
        raise not_found("draft")
    return d


@router.post("/drafts", response_model=JobOut, status_code=202)
def create_drafts(data: DraftsIn, background: BackgroundTasks, db: Session = Depends(get_db),
                  user: CurrentUser = Depends(current_user), tools: OutreachTools = Depends(get_outreach_tools)):
    profile = get_profile(db, user.workspace_id)
    if not profile or not profile.services:
        raise AppError(409, "PROFILE_MISSING", "Set up your business profile and services first.",
                       "Go to Settings > Business Profile.")
    leads = list(db.scalars(select(Company).where(Company.id.in_(data.lead_ids),
                                                  Company.workspace_id == user.workspace_id)))
    if not leads:
        raise not_found("lead")
    from app.modules.research.models import Fact
    with_facts = set(db.scalars(select(Fact.company_id).where(Fact.company_id.in_([c.id for c in leads]))))
    if not with_facts:
        raise AppError(409, "RESEARCH_FIRST", "These leads have no researched facts, so the email can't be personal.",
                       "Run Research on them first.")
    leads = [c for c in leads if c.id in with_facts]
    drafts = [EmailDraft(workspace_id=user.workspace_id, company_id=c.id, campaign_id=data.campaign_id,
                         tone=data.tone or profile.tone) for c in leads]
    db.add_all(drafts)
    db.flush()
    job = Job(workspace_id=user.workspace_id, type="draft", total=len(drafts), items={d.id: "Queued" for d in drafts})
    db.add(job)
    db.commit()
    background.add_task(service.run_draft_job, job.id, user.workspace_id, [d.id for d in drafts], tools)
    return job


@router.get("/drafts", response_model=list[DraftOut])
def list_drafts(status: str | None = None, lead_id: str | None = None, db: Session = Depends(get_db),
                user: CurrentUser = Depends(current_user)):
    q = select(EmailDraft).where(EmailDraft.workspace_id == user.workspace_id)
    if status:
        q = q.where(EmailDraft.status == status)
    if lead_id:
        q = q.where(EmailDraft.company_id == lead_id)
    return list(db.scalars(q.order_by(EmailDraft.created_at.desc())))


@router.get("/drafts/{draft_id}", response_model=DraftOut)
def get_draft(draft_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    return _draft(db, user, draft_id)


@router.put("/drafts/{draft_id}", response_model=DraftOut)
def edit_draft(draft_id: str, data: EditIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user),
               tools: OutreachTools = Depends(get_outreach_tools)):
    return service.act(db, _draft(db, user, draft_id), {"action": "edit", **data.model_dump()}, tools, user.id)


@router.post("/drafts/{draft_id}/regenerate", response_model=DraftOut)
def regenerate(draft_id: str, data: RegenerateIn, db: Session = Depends(get_db),
               user: CurrentUser = Depends(current_user), tools: OutreachTools = Depends(get_outreach_tools)):
    return service.act(db, _draft(db, user, draft_id), {"action": "regenerate", **data.model_dump()}, tools, user.id)


@router.post("/drafts/{draft_id}/approve", response_model=DraftOut)
def approve(draft_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user),
            tools: OutreachTools = Depends(get_outreach_tools)):
    return service.act(db, _draft(db, user, draft_id), {"action": "approve"}, tools, user.id)


@router.post("/drafts/{draft_id}/reject", response_model=DraftOut)
def reject(draft_id: str, data: RejectIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user),
           tools: OutreachTools = Depends(get_outreach_tools)):
    return service.act(db, _draft(db, user, draft_id), {"action": "reject", "reason": data.reason}, tools, user.id)
