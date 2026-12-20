"""Automatic follow-up drafts (sequence steps). When a step is due and the prospect has not replied, a short
follow-up is written in the same thread ("Re: ...") and put in Review. Nothing is sent without a person's
approval (SRS: mandatory human approval)."""
from __future__ import annotations

import re
from typing import Callable

from sqlalchemy import select

from app.core.db import utcnow
from app.modules.campaigns.models import FollowUp, Message
from app.modules.leads.models import Company
from app.modules.outreach.models import EmailDraft
from app.modules.profile.models import BusinessProfile

Writer = Callable[[str], str]
STOP_STATUSES = {"Replied", "Interested", "Not interested", "Unsubscribed", "Bounced", "Won", "Lost"}

FALLBACK = {
    1: "I wanted to follow up on my note below in case it got buried. Would a short call next week be useful "
       "to see whether {service} could help {company}?",
    2: "I have not heard back, so I will assume the timing is not right and will not follow up again. If "
       "{service} becomes a priority for {company}, just reply to this email.",
}


def llm_writer(prompt: str) -> str:
    from app.gateway.llm import chat_model
    return chat_model("write").invoke(prompt).content


def followup_prompt(step: int, last: bool, prev_body: str, company: str, seller: str, service: str) -> str:
    purpose = ("a polite final note that closes the loop and leaves the door open" if last
               else "a short, friendly nudge that adds one sentence of value")
    return (f"Write follow-up email number {step} from {seller} to {company}. It is {purpose}.\n"
            f"Rules: 40 to 70 words. Plain text, no subject line, no greeting, no signature. Do not repeat the "
            f"first email. Do not invent facts, numbers, clients or results. Offer: {service}.\n\n"
            f"First email:\n{prev_body[:1500]}\n\nFollow-up text only:")


def clean(text: str) -> str:
    text = re.sub(r"^\s*(subject|re):.*\n", "", text.strip(), flags=re.I)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def write_followup(step: int, last: bool, prev: Message, company: Company, profile: BusinessProfile | None,
                   writer: Writer | None) -> tuple[str, str]:
    seller = (profile.company_name if profile else "") or "our team"
    service = (profile.services[0] if profile and profile.services else "") or "our services"
    if isinstance(service, dict):
        service = service.get("name") or "our services"
    text = ""
    if writer:
        try:
            text = clean(writer(followup_prompt(step, last, prev.body, company.name, seller, service)))
        except Exception:
            text = ""
    words = len(text.split())
    if words < 15 or words > 120:
        text = FALLBACK[2 if last else 1].format(service=service, company=company.name)
    greeting = "Hello,"
    sign = (profile.signature or profile.sender_name) if profile else ""
    body = f"{greeting}\n\n{text}\n\n{sign}".strip() if sign else f"{greeting}\n\n{text}"
    subject = prev.subject if prev.subject.lower().startswith("re:") else f"Re: {prev.subject}"
    return subject, body


def draft_due_followups(db, workspace_id: str | None = None, writer: Writer | None = llm_writer, now=None) -> int:
    now = now or utcnow()
    q = select(FollowUp).where(FollowUp.status == "Open")
    if workspace_id:
        q = q.where(FollowUp.workspace_id == workspace_id)
    made = 0
    for f in db.scalars(q).all():
        due = f.due_at if f.due_at.tzinfo else f.due_at.replace(tzinfo=now.tzinfo)
        if due > now:
            continue
        company = db.get(Company, f.company_id)
        prev = db.get(Message, f.message_id)
        if not company or not prev or company.status in STOP_STATUSES:
            f.status = "Cancelled"
            continue
        profile = db.scalar(select(BusinessProfile).where(BusinessProfile.workspace_id == f.workspace_id))
        from app.modules.campaigns.models import Campaign
        campaign = db.get(Campaign, prev.campaign_id) if prev.campaign_id else None
        plan_len = len(campaign.followup_days) if campaign and campaign.followup_days is not None else 2
        subject, body = write_followup(f.step, f.step >= plan_len, prev, company, profile, writer)
        db.add(EmailDraft(workspace_id=f.workspace_id, company_id=f.company_id, campaign_id=prev.campaign_id,
                          version=1, subject=subject, body=body, status="ReadyForReview", needs=[], facts_used=[],
                          unsupported=[], prompt_version=f"followup.{f.step}",
                          history=[{"version": 1, "subject": subject, "body": body, "author": "agent",
                                    "at": now.isoformat(), "note": f"Follow-up {f.step}"}]))
        f.status = "Done"
        made += 1
    db.commit()
    return made
