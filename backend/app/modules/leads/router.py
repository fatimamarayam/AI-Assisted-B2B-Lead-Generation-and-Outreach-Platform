from dataclasses import asdict

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import CurrentUser, current_user
from app.core.errors import AppError, not_found
from app.core.repository import TenantRepository
from app.modules.icp.models import Icp
from app.modules.leads.domain import normalise_domain
from app.modules.leads.models import Company
from app.modules.leads.schemas import LeadIn, LeadOut, ScoreOut
from app.modules.scoring.engine import Attribute, Exclusion, score_lead

router = APIRouter(tags=["M04 Leads / M06 Scoring"])


class CompanyRepo(TenantRepository[Company]):
    model = Company


def lead_to_dict(c: Company) -> dict:
    return {
        "industry": c.industry, "country": c.country, "city": c.city,
        "location": {"city": c.city, "country": c.country} if (c.city or c.country) else None,
        "employees": c.employees, "revenue_usd": c.revenue_usd,
        "ownership": c.ownership, "tech_signals": c.tech_signals or [],
    }


@router.post("/leads", response_model=LeadOut, status_code=201)
def add_lead(data: LeadIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    repo = CompanyRepo(db, user.workspace_id)
    domain = normalise_domain(data.website)
    if domain and db.scalar(repo._q().where(Company.domain == domain)):
        raise AppError(409, "DUPLICATE_LEAD", "A company with this website already exists.",
                       "Open the existing lead instead.")
    fields = data.model_dump(exclude={"website"})
    return repo.add(Company(domain=domain, origin="Manual", **fields))


@router.get("/leads", response_model=list[LeadOut])
def list_leads(page: int = 1, size: int = 50, db: Session = Depends(get_db),
               user: CurrentUser = Depends(current_user)):
    size = max(1, min(size, 200))
    return CompanyRepo(db, user.workspace_id).list(offset=(max(page, 1) - 1) * size, limit=size)


@router.get("/leads/{lead_id}", response_model=LeadOut)
def get_lead(lead_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    lead = CompanyRepo(db, user.workspace_id).get(lead_id)
    if not lead:
        raise not_found("lead")
    return lead


@router.get("/leads/{lead_id}/score", response_model=ScoreOut)
def get_score(lead_id: str, icp_id: str, db: Session = Depends(get_db),
              user: CurrentUser = Depends(current_user)):
    lead = CompanyRepo(db, user.workspace_id).get(lead_id)
    icp = db.scalar(select(Icp).where(Icp.id == icp_id, Icp.workspace_id == user.workspace_id))
    if not lead:
        raise not_found("lead")
    if not icp:
        raise not_found("icp")
    result = score_lead(
        lead_to_dict(lead),
        [Attribute(**a) for a in icp.attributes],
        [Exclusion(**e) for e in icp.exclusions],
    )
    lead.completeness = result.completeness
    db.commit()
    return ScoreOut(lead_id=lead.id, icp_id=icp.id, icp_version=icp.version, **asdict(result))
