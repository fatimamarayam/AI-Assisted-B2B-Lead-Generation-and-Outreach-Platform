"""OutreachService: runs the outreach graph and stores drafts (M07)."""
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from sqlalchemy import select

from app.agents.outreach.graph import OutreachTools, build_graph
from app.agents.outreach.prompts import PROMPT_VERSION
from app.core.db import SessionLocal, utcnow
from app.core.errors import AppError
from app.modules.leads.models import Company
from app.modules.outreach.models import EmailDraft
from app.modules.profile.models import BusinessProfile
from app.agents.research.graph import host
from app.agents.research.trust import FORUM_SITES, _ends
from app.modules.research.models import Fact, Job

# One checkpointer per process: a draft waiting for review keeps its graph state here.
# After a server restart the state is rebuilt from the database (see act()).
CHECKPOINTER = InMemorySaver()


def lead_payload(db, company: Company) -> dict:
    facts = db.scalars(select(Fact).where(Fact.company_id == company.id))
    # forum / social media posts (Reddit, Quora ...) are shown with Low confidence but never used in an email
    usable = [f for f in facts if f.origin == "user" or not _ends(host(f.source_url), FORUM_SITES)]
    return {"name": company.name, "facts": [
        {"id": f.id, "field": f.field, "value": f.value, "quote": f.quote, "source_url": f.source_url} for f in usable]}


def seller_payload(p: BusinessProfile) -> dict:
    return {k: getattr(p, k) for k in ("company_name", "services", "value_proposition", "differentiators",
                                        "proof_points", "tone", "max_words", "sender_name", "signature")}


def _cfg(draft_id: str) -> dict:
    return {"configurable": {"thread_id": draft_id}}


def save_state(draft: EmailDraft, state: dict, author: str) -> None:
    old_version = draft.version
    for k in ("subject", "body", "needs", "facts_used", "unsupported", "status", "version", "tone", "reject_reason"):
        if k in state and state[k] is not None:
            setattr(draft, k, state[k])
    if draft.version != old_version:
        draft.history = draft.history + [{"version": draft.version, "subject": draft.subject, "body": draft.body,
                                          "author": author, "at": utcnow().isoformat()}]


def generate(db, draft: EmailDraft, tools: OutreachTools) -> None:
    company = db.get(Company, draft.company_id)
    profile = db.scalar(select(BusinessProfile).where(BusinessProfile.workspace_id == draft.workspace_id))
    graph = build_graph(tools, CHECKPOINTER)
    state = graph.invoke({"lead": lead_payload(db, company), "seller": seller_payload(profile), "tone": draft.tone},
                         _cfg(draft.id))
    save_state(draft, state, "agent")
    draft.prompt_version = PROMPT_VERSION
    db.commit()


def act(db, draft: EmailDraft, decision: dict, tools: OutreachTools, user_id: str) -> EmailDraft:
    """Resume the graph at human_review with the user's decision."""
    if draft.status not in ("ReadyForReview", "NeedsFix"):
        raise AppError(409, "DRAFT_NOT_IN_REVIEW", f"This draft is {draft.status} and can't be changed.")
    if decision["action"] == "approve" and draft.status != "ReadyForReview":
        raise AppError(409, "DRAFT_NEEDS_FIX", "Fix the unsupported claims before approving.",
                       "Edit the text or regenerate the draft.")
    graph = build_graph(tools, CHECKPOINTER)
    cfg = _cfg(draft.id)
    if graph.get_state(cfg).next == ("human_review",):
        state = graph.invoke(Command(resume=decision), cfg)
    else:  # no saved graph state (e.g. server restarted): rebuild it from the database
        company = db.get(Company, draft.company_id)
        profile = db.scalar(select(BusinessProfile).where(BusinessProfile.workspace_id == draft.workspace_id))
        state = graph.invoke({
            "lead": lead_payload(db, company), "seller": seller_payload(profile), "tone": draft.tone,
            "subject": draft.subject, "body": draft.body, "needs": draft.needs, "facts_used": draft.facts_used,
            "status": draft.status, "version": draft.version, "decision": decision}, cfg)
    save_state(draft, state, "user" if decision["action"] == "edit" else "agent")
    if draft.status == "Approved":
        draft.approved_by, draft.approved_at = user_id, utcnow()
    db.commit()
    db.refresh(draft)
    return draft


def _run_draft_job(job_id: str, workspace_id: str, draft_ids: list[str], tools: OutreachTools) -> None:
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        job.status = "Running"
        db.commit()
        for draft_id in draft_ids:
            draft = db.scalar(select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.workspace_id == workspace_id))
            try:
                generate(db, draft, tools)
                job.done += 1
                job.items = {**job.items, draft_id: "Done"}
            except Exception as e:  # one failure never stops the batch
                db.rollback()
                draft = db.get(EmailDraft, draft_id)
                draft.status, draft.error = "Failed", str(e)[:300]
                job.failed += 1
                job.items = {**job.items, draft_id: f"Failed: {str(e)[:200]}"}
            db.commit()
        job.status = "Done" if job.failed < job.total else "Failed"
        db.commit()
    finally:
        db.close()


def run_draft_job(job_id: str, workspace_id: str, draft_ids: list[str], tools: OutreachTools) -> None:
    """Runs with the workspace's own LLM key when it set one (FR-M02-05)."""
    from app.gateway.llm import use_workspace_llm
    with use_workspace_llm(workspace_id):
        _run_draft_job(job_id, workspace_id, draft_ids, tools)
