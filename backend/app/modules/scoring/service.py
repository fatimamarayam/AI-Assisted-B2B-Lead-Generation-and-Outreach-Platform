from sqlalchemy import select

from app.modules.icp.models import Icp
from app.modules.leads.models import Company
from app.modules.scoring.engine import Attribute, Exclusion, ScoreResult, score_lead


def lead_to_dict(c: Company) -> dict:
    return {
        "industry": c.industry, "country": c.country, "city": c.city,
        "location": {"city": c.city, "country": c.country} if (c.city or c.country) else None,
        "employees": c.employees, "revenue_usd": c.revenue_usd,
        "ownership": c.ownership, "tech_signals": c.tech_signals or [],
    }


def score_company(c: Company, icp: Icp) -> ScoreResult:
    return score_lead(lead_to_dict(c), [Attribute(**a) for a in icp.attributes],
                      [Exclusion(**e) for e in icp.exclusions])


def default_icp(db, workspace_id: str, icp_id: str | None = None) -> Icp | None:
    q = select(Icp).where(Icp.workspace_id == workspace_id)
    if icp_id:
        return db.scalar(q.where(Icp.id == icp_id))
    return db.scalar(q.order_by(Icp.is_default.desc(), Icp.created_at))
