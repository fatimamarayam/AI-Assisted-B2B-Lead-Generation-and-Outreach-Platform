"""Send queue (M08) and follow-up creation (M09). SDD 4.5.

- Only Approved drafts can be queued (C-04).
- Opt-out list checked when queuing and again right before sending (NFR-PRIV-02).
- Idempotency key per draft: a draft can never be sent twice (NFR-REL-02).
- Daily limit and a gap between sends (FR-M08-03).
"""
from collections.abc import Callable
from datetime import timedelta, timezone

from jose import jwt
from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.crypto import decrypt
from app.core.db import utcnow
from app.core.errors import AppError
from app.gateway.mail import send_smtp
from app.modules.campaigns.models import Campaign, FollowUp, MailSettings, Message, OptOut
from app.modules.leads.models import Company
from app.modules.outreach.models import EmailDraft

Sender = Callable[..., str]


def is_opted_out(db, workspace_id: str, email: str) -> bool:
    email = email.lower().strip()
    domain = email.split("@")[-1]
    return db.scalar(select(OptOut.id).where(OptOut.workspace_id == workspace_id,
                                             OptOut.email_or_domain.in_([email, domain]))) is not None


def add_opt_out(db, workspace_id: str, email_or_domain: str, reason: str) -> None:
    value = email_or_domain.lower().strip()
    exists = db.scalar(select(OptOut).where(OptOut.workspace_id == workspace_id, OptOut.email_or_domain == value))
    if not exists:
        db.add(OptOut(workspace_id=workspace_id, email_or_domain=value, reason=reason))
    # cancel anything still waiting for this address
    for m in db.scalars(select(Message).where(Message.workspace_id == workspace_id, Message.status == "Queued",
                                              func.lower(Message.to_email) == value)):
        m.status, m.error = "Blocked", "Recipient opted out"


def unsubscribe_token(workspace_id: str, email: str) -> str:
    s = get_settings()
    return jwt.encode({"ws": workspace_id, "email": email.lower(), "p": "unsub"}, s.jwt_secret, algorithm=s.jwt_algorithm)


def footer(ms: MailSettings, workspace_id: str, to_email: str) -> str:
    link = f"{get_settings().public_base_url}/api/v1/unsubscribe/{unsubscribe_token(workspace_id, to_email)}"
    lines = ["", "--", f"{ms.sender_name}"]
    if ms.company_address:
        lines.append(ms.company_address)
    lines.append(f"Not interested? Reply \"unsubscribe\" or click {link} and we will not contact you again.")
    return "\n".join(lines)


def in_send_window(c: Campaign, now=None) -> bool:
    """Business hours in the prospect's time zone (e.g. UAE: Monday to Friday, 9 to 17, Asia/Dubai)."""
    if not c.send_days and c.send_start_hour is None and c.send_end_hour is None:
        return True
    from zoneinfo import ZoneInfo
    local = (now or utcnow()).astimezone(ZoneInfo(c.timezone or "UTC"))
    if c.send_days and local.weekday() not in c.send_days:
        return False
    start, end = c.send_start_hour or 0, c.send_end_hour or 24
    return start <= local.hour < end


def email_known_invalid(db, workspace_id: str, email: str) -> bool:
    from app.modules.contacts.models import Contact
    return db.scalar(select(Contact.id).where(Contact.workspace_id == workspace_id, Contact.email == (email or "").lower(),
                                              Contact.email_status.in_(("invalid", "disposable")))) is not None


def queue_draft(db, workspace_id: str, draft: EmailDraft, to_email: str) -> Message:
    if draft.status != "Approved":
        raise AppError(409, "DRAFT_NOT_APPROVED", "Only approved drafts can be sent.", "Approve it in the Review queue.")
    ms = db.scalar(select(MailSettings).where(MailSettings.workspace_id == workspace_id))
    if not ms:
        raise AppError(409, "SMTP_MISSING", "Set up email sending first.", "Go to Settings > Email sending.")
    if is_opted_out(db, workspace_id, to_email):
        raise AppError(409, "OPTED_OUT", "This recipient has opted out. Leadora will not email them.")
    key = f"draft:{draft.id}"
    if db.scalar(select(Message.id).where(Message.idempotency_key == key)):
        raise AppError(409, "ALREADY_QUEUED", "This draft has already been sent or queued.")
    body = draft.body.rstrip() + "\n" + footer(ms, workspace_id, to_email)
    m = Message(workspace_id=workspace_id, company_id=draft.company_id, draft_id=draft.id,
                campaign_id=draft.campaign_id, to_email=to_email.strip(), subject=draft.subject, body=body,
                idempotency_key=key)
    db.add(m)
    db.commit()
    return m


def _smtp_sender(ms: MailSettings) -> Sender:
    def send(to_email: str, subject: str, body: str) -> str:
        return send_smtp(ms.host, ms.port, ms.username, decrypt(ms.password_enc), ms.use_tls,
                         ms.sender_name, ms.sender_email, to_email, subject, body)
    return send


def process_queue(db, workspace_id: str, sender: Sender | None = None, sleep=None) -> dict:
    """Send queued messages for one workspace. Called by the scheduler and by POST /messages/process."""
    import time

    s = get_settings()
    sleep = sleep or time.sleep
    ms = db.scalar(select(MailSettings).where(MailSettings.workspace_id == workspace_id))
    if not ms:
        return {"sent": 0, "failed": 0, "blocked": 0, "left": 0}
    sender = sender or _smtp_sender(ms)
    day_start = utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
    sent_today = db.scalar(select(func.count(Message.id)).where(
        Message.workspace_id == workspace_id, Message.status == "Sent", Message.sent_at >= day_start)) or 0
    queued = list(db.scalars(select(Message).where(Message.workspace_id == workspace_id, Message.status == "Queued",
                                                   Message.direction == "out").order_by(Message.created_at)))
    paused = set(db.scalars(select(Campaign.id).where(Campaign.workspace_id == workspace_id, Campaign.status != "Active")))
    queued = [m for m in queued if m.campaign_id not in paused]  # a paused campaign's emails wait in the queue
    closed = {c.id for c in db.scalars(select(Campaign).where(Campaign.workspace_id == workspace_id))
              if not in_send_window(c)}
    queued = [m for m in queued if m.campaign_id not in closed]  # outside the campaign's sending hours: wait
    result = {"sent": 0, "failed": 0, "blocked": 0}
    for i, m in enumerate(queued):
        if sent_today >= ms.daily_limit:
            break
        if is_opted_out(db, workspace_id, m.to_email):
            m.status, m.error = "Blocked", "Recipient opted out"
            result["blocked"] += 1
            db.commit()
            continue
        if email_known_invalid(db, workspace_id, m.to_email):
            m.status, m.error = "Blocked", "Email verifier: this address does not exist (sending it would bounce)"
            result["blocked"] += 1
            db.commit()
            continue
        m.status, m.attempts = "Sending", m.attempts + 1  # marked before sending: a crash never re-sends
        db.commit()
        try:
            m.smtp_message_id = sender(m.to_email, m.subject, m.body)
            m.status, m.sent_at, m.error = "Sent", utcnow(), None
            sent_today += 1
            result["sent"] += 1
            after_sent(db, m, s.followup_days)
        except Exception as e:
            m.status = "Queued" if m.attempts < 3 else "Failed"
            m.error = str(e)[:300]
            if m.status == "Failed":
                result["failed"] += 1
        db.commit()
        if i < len(queued) - 1 and s.send_gap_seconds:
            sleep(s.send_gap_seconds)
    result["left"] = db.scalar(select(func.count(Message.id)).where(
        Message.workspace_id == workspace_id, Message.status == "Queued")) or 0
    return result


def after_sent(db, m: Message, followup_days: int) -> None:
    draft = db.get(EmailDraft, m.draft_id) if m.draft_id else None
    if draft:
        draft.status = "Sent"
    company = db.get(Company, m.company_id)
    if company and company.status in ("New", "Researching", "Researched"):
        company.status = "Contacted"
    steps = db.scalar(select(func.count(FollowUp.id)).where(FollowUp.company_id == m.company_id)) or 0
    campaign = db.get(Campaign, m.campaign_id) if m.campaign_id else None
    plan = campaign.followup_days if campaign and campaign.followup_days is not None else \
        [followup_days] * get_settings().max_followups
    if steps < len(plan):
        db.add(FollowUp(workspace_id=m.workspace_id, company_id=m.company_id, message_id=m.id, step=steps + 1,
                        due_at=utcnow() + timedelta(days=plan[steps])))


def cancel_followups(db, company_id: str) -> None:
    for f in db.scalars(select(FollowUp).where(FollowUp.company_id == company_id, FollowUp.status == "Open")):
        f.status = "Cancelled"


def aware(dt):
    return dt.replace(tzinfo=timezone.utc) if dt is not None and dt.tzinfo is None else dt
