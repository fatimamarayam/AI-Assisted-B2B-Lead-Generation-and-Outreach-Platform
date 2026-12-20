from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.research.graph import ResearchTools, default_tools
from app.core.db import get_db
from app.core.deps import CurrentUser, current_user
from app.core.errors import not_found
from app.modules.leads.models import Company
from app.modules.research.models import Fact, Job
from app.agents.research.trust import source_confidence
from app.modules.research.service import apply_facts_to_company, run_research_job

router = APIRouter(tags=["M05 Company Research"])


def get_tools() -> ResearchTools:  # overridden in tests
    return default_tools()


class ResearchIn(BaseModel):
    lead_ids: list[str] = Field(min_length=1, max_length=100)


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    type: str
    status: str
    total: int
    done: int
    failed: int
    items: dict


class FactIn(BaseModel):
    field: str = Field(min_length=1, max_length=60)
    value: str = Field(min_length=1)
    source_url: str = Field(min_length=1, description="Where you found it (a link, or 'phone call' etc.)")


class FactOut(FactIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    quote: str
    event_type: str | None
    origin: str
    retrieved_at: datetime
    confidence: str = "Low"  # High | Medium | Low | User (20 Dec meeting)
    confidence_reason: str = ""


def fact_out(f: Fact, domain: str | None) -> FactOut:
    level, reason = source_confidence(f.source_url, domain, f.event_type, f.origin)
    return FactOut.model_validate(f).model_copy(update={"confidence": level, "confidence_reason": reason})


@router.post("/research", response_model=JobOut, status_code=202)
def start_research(data: ResearchIn, background: BackgroundTasks, db: Session = Depends(get_db),
                   user: CurrentUser = Depends(current_user), tools: ResearchTools = Depends(get_tools)):
    job = Job(workspace_id=user.workspace_id, type="research", total=len(data.lead_ids),
              items={i: "Queued" for i in data.lead_ids})
    db.add(job)
    db.commit()
    background.add_task(run_research_job, job.id, user.workspace_id, data.lead_ids, tools)
    return job


class DiscoverIn(BaseModel):
    limit: int = Field(default=20, ge=1, le=50)


@router.post("/discover", response_model=JobOut, status_code=202)
def start_discovery(data: DiscoverIn, background: BackgroundTasks, db: Session = Depends(get_db),
                    user: CurrentUser = Depends(current_user), tools: ResearchTools = Depends(get_tools)):
    """FR-M04-05: find up to `limit` new companies that match the default ICP."""
    from app.modules.research.discovery import run_discover_job
    job = Job(workspace_id=user.workspace_id, type="discover", total=data.limit, items={})
    db.add(job)
    db.commit()
    background.add_task(run_discover_job, job.id, user.workspace_id, data.limit, tools.search)
    return job


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    job = db.scalar(select(Job).where(Job.id == job_id, Job.workspace_id == user.workspace_id))
    if not job:
        raise not_found("job")
    return job


def _lead(db: Session, user: CurrentUser, lead_id: str) -> Company:
    c = db.scalar(select(Company).where(Company.id == lead_id, Company.workspace_id == user.workspace_id))
    if not c:
        raise not_found("lead")
    return c


@router.get("/leads/{lead_id}/facts", response_model=list[FactOut])
def list_facts(lead_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    company = _lead(db, user, lead_id)
    facts = db.scalars(select(Fact).where(Fact.company_id == lead_id).order_by(Fact.field))
    return [fact_out(f, company.domain) for f in facts]


@router.post("/leads/{lead_id}/facts", response_model=FactOut, status_code=201)
def add_fact(lead_id: str, data: FactIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """Manual fact, marked user-entered; it overrides agent facts (FR-M05-07)."""
    company = _lead(db, user, lead_id)
    fact = Fact(workspace_id=user.workspace_id, company_id=lead_id, origin="user", quote="", **data.model_dump())
    db.add(fact)
    db.flush()
    apply_facts_to_company(company, list(db.scalars(select(Fact).where(Fact.company_id == lead_id))))
    db.commit()
    return fact_out(fact, company.domain)


@router.delete("/leads/{lead_id}/facts/{fact_id}", status_code=204)
def delete_fact(lead_id: str, fact_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """FR-M05-07: the user can remove a wrong fact. The lead's columns are rebuilt from the remaining facts."""
    company = _lead(db, user, lead_id)
    fact = db.scalar(select(Fact).where(Fact.id == fact_id, Fact.company_id == lead_id, Fact.workspace_id == user.workspace_id))
    if not fact:
        raise not_found("fact")
    from app.modules.research.service import clear_agent_values
    col_fields = {fact.field}
    if fact.origin == "agent":
        clear_agent_values(company, [fact], col_fields)
    else:
        from app.modules.research.service import _col
        col = _col(fact.field)
        if col:
            setattr(company, col, "" if col == "description" else None)
        if fact.field in ("tech_signal", "trigger_event"):
            company.tech_signals = [x for x in (company.tech_signals or []) if x != fact.value]
    db.delete(fact)
    db.flush()
    apply_facts_to_company(company, list(db.scalars(select(Fact).where(Fact.company_id == lead_id))))
    db.commit()
