from datetime import datetime
from typing import Callable

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.replies.classifier import Classification, Label, classify
from app.core.db import get_db
from app.core.deps import CurrentUser, current_user
from app.core.errors import AppError, not_found
from app.modules.campaigns.models import Message
from app.modules.campaigns.service import add_opt_out, cancel_followups
from app.modules.leads.models import Company
from app.modules.replies.models import Reply

router = APIRouter(tags=["M09 Reply Handling and Follow-ups"])


def get_classifier() -> Callable[[str], Classification] | None:  # overridden in tests
    return None


class ReplyIn(BaseModel):
    text: str = Field(min_length=1, max_length=20000)
    from_email: str = ""


class ReplyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    company_id: str
    message_id: str | None
    from_email: str
    text: str
    label: str
    confidence: float
    rationale: str
    overridden: bool
    created_at: datetime
    company_name: str = ""


class LabelIn(BaseModel):
    label: Label


def apply_rules(db, company: Company, reply: Reply) -> None:
    """FR-M09-03..06: any reply stops follow-ups; Unsubscribe opts out; Interested goes to the top."""
    cancel_followups(db, company.id)
    if reply.label == "Unsubscribe":
        target = reply.from_email
        if not target and reply.message_id:
            target = db.get(Message, reply.message_id).to_email
        if target:
            add_opt_out(db, company.workspace_id, target, "Replied: unsubscribe")
        company.status = "Closed"
    elif reply.label == "Interested":
        company.status = "Interested"
    elif reply.label == "Objection":
        company.status = "Closed"
    else:
        company.status = "Replied"


@router.post("/leads/{lead_id}/replies", response_model=ReplyOut, status_code=201)
def add_reply(lead_id: str, data: ReplyIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user),
              llm=Depends(get_classifier)):
    company = db.scalar(select(Company).where(Company.id == lead_id, Company.workspace_id == user.workspace_id))
    if not company:
        raise not_found("lead")
    last = db.scalar(select(Message).where(Message.company_id == lead_id, Message.direction == "out",
                                           Message.status == "Sent").order_by(Message.sent_at.desc()))
    try:
        c = classify(data.text, llm)
    except Exception as e:
        raise AppError(503, "CLASSIFIER_UNAVAILABLE", f"Could not classify the reply: {e}", "Check that Ollama is running.")
    r = Reply(workspace_id=user.workspace_id, company_id=lead_id, message_id=last.id if last else None,
              from_email=data.from_email or (last.to_email if last else ""), text=data.text,
              label=c.label, confidence=c.confidence, rationale=c.rationale)
    db.add(r)
    apply_rules(db, company, r)
    db.commit()
    return ReplyOut.model_validate(r).model_copy(update={"company_name": company.name})


@router.get("/replies", response_model=list[ReplyOut])
def list_replies(db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    rows = db.execute(select(Reply, Company.name).join(Company, Company.id == Reply.company_id)
                      .where(Reply.workspace_id == user.workspace_id).order_by(Reply.created_at.desc())).all()
    return [ReplyOut.model_validate(r).model_copy(update={"company_name": n}) for r, n in rows]


@router.patch("/replies/{reply_id}", response_model=ReplyOut)
def override_label(reply_id: str, data: LabelIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    r = db.scalar(select(Reply).where(Reply.id == reply_id, Reply.workspace_id == user.workspace_id))
    if not r:
        raise not_found("reply")
    r.label, r.overridden, r.rationale = data.label, True, "Label set by user."
    company = db.get(Company, r.company_id)
    apply_rules(db, company, r)
    db.commit()
    return ReplyOut.model_validate(r).model_copy(update={"company_name": company.name})
