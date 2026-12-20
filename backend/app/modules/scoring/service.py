import re
from sqlalchemy import select

from app.modules.icp.models import Icp
from app.modules.leads.models import Company
from app.modules.scoring import semantic  # noqa: F401  (registers the embedding cache table)
from app.modules.scoring.engine import Attribute, Exclusion, ScoreResult, score_lead


_GOV = re.compile(r"\b(government|ministry|federal|municipal|municipality|state[- ]owned|public sector|authority)\b", re.I)
_PPP = re.compile(r"\b(public[- ]private|ppp)\b", re.I)
_PRIVATE = re.compile(r"\bprivate(ly)?\b", re.I)
# A parent that is itself a company group or holding (e.g. 'Arabian Healthcare Group') means private ownership (D-17).
_CORP_PARENT = re.compile(r"\b(group|holding|holdings|llc|l\.l\.c|ltd|limited|inc|corp|corporation|investments?|capital|partners)\b\.?", re.I)


def ownership_type(v: str | None) -> str | None:
    """Ownership is a TYPE (private, government...). A parent company's name such as 'Arabian Healthcare Group'
    is not itself a type. A parent that is a company group or holding means Private (D-17); any other
    name counts as unknown (needs research) instead of a mismatch (D-14)."""
    if not v:
        return None
    if _GOV.search(v):
        return "Government"
    if _PPP.search(v):
        return "Public-private partnership"
    if _PRIVATE.search(v):
        return v
    if _CORP_PARENT.search(v):
        return "Private"
    return None


UAE_REGIONS = {"dubai": "Dubai", "jebel ali": "Dubai", "abu dhabi": "Abu Dhabi", "al ain": "Abu Dhabi",
               "mussafah": "Abu Dhabi", "sharjah": "Sharjah", "khor fakkan": "Sharjah", "ajman": "Ajman",
               "ras al khaimah": "Ras Al Khaimah", "rak": "Ras Al Khaimah", "fujairah": "Fujairah",
               "umm al quwain": "Umm Al Quwain"}
IT_SPEND_SHARE = 0.035  # healthcare providers spend roughly 3-4% of revenue on IT (assumption, stated in reasons)


def region_from_city(city: str | None) -> str | None:
    """'Al Qusaidat, Ras Al Khaimah' -> 'Ras Al Khaimah' (the emirate is the region for UAE leads)."""
    if not city:
        return None
    for part in [city] + re.split(r"[,/|]", city):
        r = UAE_REGIONS.get(part.strip().lower())
        if r:
            return r
    return None


def estimate_budget(revenue_usd: int | None) -> int | None:
    return int(revenue_usd * IT_SPEND_SHARE) if revenue_usd else None


def lead_to_dict(c: Company) -> dict:
    return {
        "industry": c.industry, "country": c.country, "city": c.city,
        "location": {"city": c.city, "country": c.country} if (c.city or c.country) else None,
        "employees": c.employees, "revenue_usd": c.revenue_usd,
        "region": c.region or region_from_city(c.city), "beds": c.beds,
        "budget_usd": c.budget_usd or estimate_budget(c.revenue_usd),
        "ownership": ownership_type(c.ownership), "tech_signals": c.tech_signals or [],
    }


def thresholds(c: Company) -> tuple[float, float]:
    """The workspace's Hot and Warm thresholds (FR-M06-04), default 75 and 50."""
    from sqlalchemy.orm import object_session
    from app.modules.auth.models import Workspace
    db = object_session(c)
    ws = db.get(Workspace, c.workspace_id) if db is not None else None
    if ws is None:
        return 75.0, 50.0
    return ws.hot_threshold or 75.0, ws.warm_threshold or 50.0


def score_company(c: Company, icp: Icp, compute_semantic: bool = False) -> ScoreResult:
    """compute_semantic=False uses only cached embeddings (fast, for lists and the dashboard); the lead's own
    score request computes missing embeddings once."""
    from sqlalchemy.orm import object_session
    from app.modules.scoring.semantic import semantic_score
    hot, warm = thresholds(c)
    db = object_session(c)
    sem = semantic_score(db, c, icp, compute_semantic) if db is not None else None
    lead = lead_to_dict(c)
    if db is not None:  # "Healthcare" is vague; the sub-industry ("Tertiary Care Hospital") is often the better match
        from app.modules.research.models import Fact
        subs = [f.value for f in db.scalars(select(Fact).where(Fact.company_id == c.id, Fact.field == "sub_industry"))]
        if subs:
            lead["industry"] = ", ".join(dict.fromkeys([x for x in [c.industry, *subs] if x]))
    return score_lead(lead, [Attribute(**a) for a in icp.attributes],
                      [Exclusion(**e) for e in icp.exclusions], semantic_score=sem, hot=hot, warm=warm)


def default_icp(db, workspace_id: str, icp_id: str | None = None) -> Icp | None:
    q = select(Icp).where(Icp.workspace_id == workspace_id)
    if icp_id:
        return db.scalar(q.where(Icp.id == icp_id))
    return db.scalar(q.order_by(Icp.is_default.desc(), Icp.created_at))
