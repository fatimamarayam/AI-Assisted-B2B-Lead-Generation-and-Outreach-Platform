"""Dashboard metrics and CSV export (M10)."""
import csv
import io
from collections import Counter

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.deps import CurrentUser, current_user
from app.modules.contacts.models import Contact
from app.modules.campaigns.models import Campaign, CampaignLead, Message
from app.modules.leads.models import Company
from app.modules.outreach.models import EmailDraft
from app.modules.replies.models import Reply
from app.modules.research.models import Fact
from app.modules.scoring.service import default_icp, score_company

router = APIRouter(tags=["M10 Dashboard"])


def _companies(db, ws: str, campaign_id: str | None) -> list[Company]:
    q = select(Company).where(Company.workspace_id == ws)
    if campaign_id:
        q = q.where(Company.id.in_(select(CampaignLead.company_id).where(CampaignLead.campaign_id == campaign_id)))
    return list(db.scalars(q))


@router.get("/dashboard/funnel")
def funnel(campaign_id: str | None = None, icp_id: str | None = None, db: Session = Depends(get_db),
           user: CurrentUser = Depends(current_user)):
    ws = user.workspace_id
    companies = _companies(db, ws, campaign_id)
    ids = {c.id for c in companies}
    icp = default_icp(db, ws, icp_id)
    # a funnel stage is a subset of the one before it: only researched leads can be qualified (demo prep, Dec 12)
    qualified = sum(1 for c in companies if icp and c.status not in ("New", "Researching")
                    and score_company(c, icp).tier in ("Hot", "Warm"))
    drafts = [d for d in db.scalars(select(EmailDraft).where(EmailDraft.workspace_id == ws)) if d.company_id in ids]
    sent = {m.company_id for m in db.scalars(select(Message).where(Message.workspace_id == ws, Message.status == "Sent"))
            if m.company_id in ids}
    replies = [r for r in db.scalars(select(Reply).where(Reply.workspace_id == ws)) if r.company_id in ids]
    replied = {r.company_id for r in replies}
    interested = {r.company_id for r in replies if r.label == "Interested"}
    stages = [
        ("Leads", len(companies)),
        ("Researched", sum(1 for c in companies if c.status not in ("New", "Researching"))),
        ("Qualified (Hot/Warm)", qualified),
        ("Drafted", len({d.company_id for d in drafts})),
        ("Approved", len({d.company_id for d in drafts if d.status in ("Approved", "Sent")})),
        ("Sent", len(sent)),
        ("Replied", len(replied)),
        ("Interested", len(interested)),
    ]
    return {"stages": [{"stage": s, "count": n} for s, n in stages],
            "reply_rate": round(len(replied) / len(sent), 3) if sent else 0.0,
            "positive_reply_rate": round(len(interested) / len(sent), 3) if sent else 0.0}


@router.get("/dashboard/stats")
def stats(icp_id: str | None = None, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    ws = user.workspace_id
    icp = default_icp(db, ws, icp_id)
    tiers: Counter = Counter()
    buckets = [0] * 10  # 0-9, 10-19, ... 90-100
    leads = []  # per-lead fit scores for the dashboard chart (supervisor feedback, 18 Dec)
    for c in _companies(db, ws, None):
        if not icp:
            break
        r = score_company(c, icp)
        tiers[r.tier] += 1
        leads.append({"id": c.id, "name": c.name, "fit_score": r.fit_score, "tier": r.tier, "status": c.status})
        if r.tier != "Disqualified":
            buckets[min(int(r.fit_score // 10), 9)] += 1
    triggers = Counter(f.event_type or "other" for f in db.scalars(
        select(Fact).where(Fact.workspace_id == ws, Fact.field == "trigger_event")))
    # FR-M10-03: reply rate and positive reply rate per campaign
    sent_by: dict[str, set] = {}
    for m in db.scalars(select(Message).where(Message.workspace_id == ws, Message.status == "Sent")):
        if m.campaign_id:
            sent_by.setdefault(m.campaign_id, set()).add(m.company_id)
    replies = list(db.scalars(select(Reply).where(Reply.workspace_id == ws)))
    per_campaign = []
    for camp in db.scalars(select(Campaign).where(Campaign.workspace_id == ws)):
        sent = sent_by.get(camp.id, set())
        replied = {r.company_id for r in replies if r.company_id in sent}
        positive = {r.company_id for r in replies if r.company_id in sent and r.label == "Interested"}
        per_campaign.append({"campaign_id": camp.id, "name": camp.name, "sent": len(sent), "replied": len(replied),
                             "reply_rate": round(len(replied) / len(sent), 3) if sent else 0.0,
                             "positive_reply_rate": round(len(positive) / len(sent), 3) if sent else 0.0})
    # Hunter-style usage counters (20 Dec): leads, contacts found, verified emails, emails sent
    in_ws = Contact.company_id.in_(select(Company.id).where(Company.workspace_id == ws))
    counters = {
        "leads": db.scalar(select(func.count()).select_from(Company).where(Company.workspace_id == ws)) or 0,
        "contacts": db.scalar(select(func.count()).select_from(Contact).where(in_ws, Contact.email != "")) or 0,
        "verified": db.scalar(select(func.count()).select_from(Contact).where(in_ws, Contact.email_status == "valid")) or 0,
        "sent": db.scalar(select(func.count()).select_from(Message).where(Message.workspace_id == ws, Message.status == "Sent")) or 0,
    }
    return {"icp_id": icp.id if icp else None, "campaigns": per_campaign, "counters": counters,
            "tiers": {t: tiers.get(t, 0) for t in ("Hot", "Warm", "Cold", "Disqualified")},
            "score_histogram": [{"range": f"{i * 10}-{i * 10 + 9 if i < 9 else 100}", "count": n} for i, n in enumerate(buckets)],
            "top_triggers": [{"type": t, "count": n} for t, n in triggers.most_common(5)],
            "leads": sorted(leads, key=lambda x: -x["fit_score"])}


def _safe(v):
    """CSV/formula injection guard: a cell starting with = + - @ would run as a formula in Excel."""
    v = "" if v is None else v
    return "'" + v if isinstance(v, str) and v[:1] in ("=", "+", "-", "@", "\t", "\r") else v


@router.get("/leads-export.csv")
def export_csv(icp_id: str | None = None, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    ws = user.workspace_id
    icp = default_icp(db, ws, icp_id)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Company", "Website", "Industry", "Country", "City", "Employees", "Ownership", "Status",
                "FitScore", "Tier", "Completeness", "Top reasons"])
    for c in _companies(db, ws, None):
        r = score_company(c, icp) if icp else None
        w.writerow([_safe(x) for x in [c.name, c.domain or "", c.industry or "", c.country or "", c.city or "", c.employees or "",
                    c.ownership or "", c.status, r.fit_score if r else "", r.tier if r else "",
                    f"{round(r.completeness * 100)}%" if r else "",
                    "; ".join(f"{x.direction}{x.detail}" for x in r.reasons) if r else ""]])
    buf.seek(0)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": "attachment; filename=leadora_leads.csv"})
