"""ResearchService: runs the research agent for many leads and saves cited facts (M05)."""
import time

from sqlalchemy import delete, select

from app.agents.research.graph import PROMPT_VERSION, ResearchTools, hints_from_icp, run_research
from app.core.db import SessionLocal
from app.modules.leads.importer import to_int
from app.modules.leads.models import Company
from app.modules.research.models import AgentRun, Fact, Job

MAX_RETRIES = 2  # FR-M05-06

# Profile facts that also fill the company's own columns (first fact wins; user facts win over agent).
COLUMN_FIELDS = {"industry": "industry", "country": "country", "city": "city", "ownership": "ownership",
                 "description": "description", "region": "region"}
NUMBER_COLUMNS = ("employees", "revenue_usd", "beds", "budget_usd")


def apply_facts_to_company(c: Company, facts: list[Fact]) -> None:
    user_first = sorted(facts, key=lambda f: 0 if f.origin == "user" else 1)
    seen: set[str] = set()
    signals: list[str] = list(c.tech_signals or [])
    filled: list[str] = list(c.agent_fields or [])
    for f in user_first:
        # user facts always win; agent facts only fill columns that are still empty
        col = _col(f.field)
        if col in ("employees", "beds") and f.origin == "agent" and getattr(f, "event_type", None) == "group_level":
            continue  # the parent group's headcount is not the lead's size: leave it unknown (lab run on 5.6)
        if col and col not in seen:
            value = to_int(f.value) if col in NUMBER_COLUMNS else f.value
            if col != "description" and isinstance(value, str):
                value = value[:200]
            if value not in (None, "") and (f.origin == "user" or getattr(c, col) in (None, "")):
                setattr(c, col, value)
                seen.add(col)
                if f.origin == "agent" and col not in filled:
                    filled.append(col)
                elif f.origin == "user" and col in filled:
                    filled.remove(col)
        elif f.field in ("tech_signal", "trigger_event") and f.value not in signals:  # an opening is a signal too
            signals.append(f.value)
    c.tech_signals = signals
    c.agent_fields = filled


def _col(field: str) -> str | None:
    return COLUMN_FIELDS.get(field) or (field if field in NUMBER_COLUMNS else None)


def clear_agent_values(c: Company, old_agent_facts: list[Fact], new_fields: set[str] | None = None) -> None:
    """Empty the columns that an earlier agent run filled, so the new run's facts replace them (D-19, D-25).
    The lead remembers those columns in agent_fields. For a lead researched before Sprint 4.9 (agent_fields
    is None) every column that an earlier agent fact covered is treated as agent-filled. A value the user
    typed later is never touched, because a user fact removes the column from agent_fields.
    new_fields: only columns the new run found again are cleared; the rest keep the earlier value (D-27)."""
    if c.agent_fields is None:
        cols = {_col(f.field) for f in old_agent_facts} - {None}
    else:
        cols = set(c.agent_fields)
    if new_fields is not None:
        cols &= {_col(f) for f in new_fields} - {None}
    for col in cols:
        setattr(c, col, "" if col == "description" else None)
    c.agent_fields = [x for x in (c.agent_fields or []) if x not in cols]
    sig = {"tech_signal", "trigger_event"} & set(new_fields if new_fields is not None else {"tech_signal", "trigger_event"})
    old = {f.value for f in old_agent_facts if f.field in sig}
    if old:  # signals from the earlier run are replaced by the new run's signals
        c.tech_signals = [x for x in (c.tech_signals or []) if x not in old]


def research_one(db, workspace_id: str, company: Company, tools: ResearchTools) -> None:
    started = time.monotonic()
    company.status = "Researching"
    db.commit()
    from app.modules.scoring.service import default_icp

    result = run_research(company.name, company.domain, tools, hints_from_icp(default_icp(db, workspace_id)))
    new_facts = result.get("facts", [])
    if new_facts:
        # A field the new run found again replaces the earlier agent facts for that field. A field it did not
        # find keeps its earlier cited facts, because free search returns different results each time (D-27).
        # User facts always stay.
        new_fields = {f["field"] for f in new_facts}
        old = list(db.scalars(select(Fact).where(Fact.company_id == company.id, Fact.origin == "agent")))
        clear_agent_values(company, old, new_fields)
        db.execute(delete(Fact).where(Fact.company_id == company.id, Fact.origin == "agent",
                                      Fact.field.in_(new_fields)))
        kept = sorted({f.field for f in old} - new_fields)
        if kept:
            result.setdefault("log", []).append("kept earlier facts for: " + ", ".join(kept))
    else:
        result.setdefault("log", []).append("no new facts: earlier facts kept")
    for f in new_facts:
        db.add(Fact(workspace_id=workspace_id, company_id=company.id, field=f["field"], value=f["value"],
                    source_url=f["source_url"], quote=f["quote"], event_type=f.get("event_type"), origin="agent"))
    if not company.domain and result.get("domain"):
        company.domain = result["domain"]
    db.flush()
    facts = list(db.scalars(select(Fact).where(Fact.company_id == company.id)))
    apply_facts_to_company(company, facts)
    company.status = "Researched"
    db.add(AgentRun(workspace_id=workspace_id, type="research", company_id=company.id,
                    prompt_version=PROMPT_VERSION, log=result.get("log", []),
                    urls=sorted({d["url"] for d in result.get("docs", [])}),
                    facts_kept=len(result.get("facts", [])), facts_dropped=result.get("dropped", 0),
                    duration_s=round(time.monotonic() - started, 2)))
    db.commit()


def _run_research_job(job_id: str, workspace_id: str, lead_ids: list[str], tools: ResearchTools) -> None:
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        job.status = "Running"
        db.commit()
        for lead_id in lead_ids:
            company = db.scalar(select(Company).where(Company.id == lead_id, Company.workspace_id == workspace_id))
            if not company:
                job.items = {**job.items, lead_id: "Not found"}
                job.failed += 1
                db.commit()
                continue
            error = None
            for _attempt in range(MAX_RETRIES + 1):
                try:
                    research_one(db, workspace_id, company, tools)
                    error = None
                    break
                except Exception as e:  # one failing lead never stops the job (NFR-REL-01)
                    db.rollback()
                    error = str(e)[:300]
            if error:
                company.status = "New"
                job.failed += 1
                job.items = {**job.items, lead_id: f"Failed: {error}"}
                db.add(AgentRun(workspace_id=workspace_id, type="research", company_id=lead_id, error=error))
            else:
                job.done += 1
                job.items = {**job.items, lead_id: "Done"}
            db.commit()
        job.status = "Done" if job.failed < job.total else "Failed"
        db.commit()
    finally:
        db.close()


def run_research_job(job_id: str, workspace_id: str, lead_ids: list[str], tools: ResearchTools) -> None:
    """Runs with the workspace's own LLM key when it set one (FR-M02-05)."""
    from app.gateway.llm import use_workspace_llm
    with use_workspace_llm(workspace_id):
        _run_research_job(job_id, workspace_id, lead_ids, tools)
