from datetime import datetime

from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse
from jose import JWTError, jwt
from pydantic import field_validator, BaseModel, ConfigDict, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.crypto import encrypt
from app.core.db import get_db
from app.core.deps import CurrentUser, current_user, require_admin
from app.core.errors import AppError, not_found
from app.modules.campaigns import service
from app.modules.campaigns.models import Campaign, CampaignLead, FollowUp, MailSettings, Message
from app.modules.leads.models import Company
from app.modules.outreach.models import EmailDraft

router = APIRouter(tags=["M08 Campaigns and Email Delivery"])


# ---------- campaigns ----------
class CampaignIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    icp_id: str | None = None
    followup_days: list[int] | None = Field(default=None, max_length=5)  # up to 5 follow-ups, like Hunter
    send_days: list[int] | None = None  # 0=Mon .. 6=Sun
    send_start_hour: int | None = Field(default=None, ge=0, le=23)
    send_end_hour: int | None = Field(default=None, ge=1, le=24)
    timezone: str | None = None

    @field_validator("followup_days")
    @classmethod
    def _days(cls, v):
        if v is not None and any(d < 1 or d > 30 for d in v):
            raise ValueError("Each follow-up delay must be 1 to 30 days.")
        return v

    @field_validator("send_days")
    @classmethod
    def _weekdays(cls, v):
        if v is not None and any(d < 0 or d > 6 for d in v):
            raise ValueError("Days are 0 (Monday) to 6 (Sunday).")
        return v

    @field_validator("timezone")
    @classmethod
    def _tz(cls, v):
        if v:
            from zoneinfo import ZoneInfo
            try:
                ZoneInfo(v)
            except Exception:
                raise ValueError("Unknown time zone, use a name like Asia/Dubai.")
        return v


class CampaignOut(CampaignIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    status: str
    lead_ids: list[str] = []


def _campaign(db, user, cid) -> Campaign:
    c = db.scalar(select(Campaign).where(Campaign.id == cid, Campaign.workspace_id == user.workspace_id))
    if not c:
        raise not_found("campaign")
    return c


def _out(db, c: Campaign) -> CampaignOut:
    ids = list(db.scalars(select(CampaignLead.company_id).where(CampaignLead.campaign_id == c.id)))
    return CampaignOut(id=c.id, name=c.name, icp_id=c.icp_id, status=c.status, lead_ids=ids,
                       followup_days=c.followup_days, send_days=c.send_days, send_start_hour=c.send_start_hour,
                       send_end_hour=c.send_end_hour, timezone=c.timezone)


@router.get("/campaigns", response_model=list[CampaignOut])
def list_campaigns(db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    return [_out(db, c) for c in db.scalars(select(Campaign).where(Campaign.workspace_id == user.workspace_id))]


@router.post("/campaigns", response_model=CampaignOut, status_code=201)
def create_campaign(data: CampaignIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    c = Campaign(workspace_id=user.workspace_id, **data.model_dump())
    db.add(c)
    db.commit()
    return _out(db, c)


class CampaignPatch(CampaignIn):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    status: str | None = Field(default=None, pattern="^(Active|Paused|Archived)$")  # Paused: queued emails wait


@router.patch("/campaigns/{cid}", response_model=CampaignOut)
def update_campaign(cid: str, data: CampaignPatch, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    c = _campaign(db, user, cid)
    for k, v in data.model_dump(exclude_none=True).items():
        setattr(c, k, v)
    db.commit()
    return _out(db, c)


class LeadIds(BaseModel):
    lead_ids: list[str] = Field(min_length=1)


@router.post("/campaigns/{cid}/leads", response_model=CampaignOut)
def add_leads(cid: str, data: LeadIds, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    c = _campaign(db, user, cid)
    have = set(db.scalars(select(CampaignLead.company_id).where(CampaignLead.campaign_id == cid)))
    valid = set(db.scalars(select(Company.id).where(Company.id.in_(data.lead_ids), Company.workspace_id == user.workspace_id)))
    for lid in valid - have:
        db.add(CampaignLead(workspace_id=user.workspace_id, campaign_id=cid, company_id=lid))
    db.commit()
    return _out(db, c)


@router.delete("/campaigns/{cid}/leads/{lead_id}", response_model=CampaignOut)
def remove_lead(cid: str, lead_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """FR-M08-01: remove a lead from a campaign (the lead itself is kept)."""
    c = _campaign(db, user, cid)
    link = db.scalar(select(CampaignLead).where(CampaignLead.campaign_id == cid, CampaignLead.company_id == lead_id,
                                                CampaignLead.workspace_id == user.workspace_id))
    if link:
        db.delete(link)
        db.commit()
    return _out(db, c)


# ---------- campaign progress and sending (supervisor feedback, 18 Dec) ----------
@router.get("/campaigns/{cid}/progress")
def campaign_progress(cid: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """One row per lead: its latest draft, its latest email and whether it replied."""
    from app.modules.replies.models import Reply
    c = _campaign(db, user, cid)
    ws = user.workspace_id
    ids = list(db.scalars(select(CampaignLead.company_id).where(CampaignLead.campaign_id == cid)))
    rows = []
    for co in db.scalars(select(Company).where(Company.id.in_(ids), Company.workspace_id == ws)):
        draft = db.scalar(select(EmailDraft).where(EmailDraft.company_id == co.id, EmailDraft.workspace_id == ws,
                                                   EmailDraft.status != "Generating")
                          .order_by(EmailDraft.created_at.desc()).limit(1))
        msg = db.scalar(select(Message).where(Message.company_id == co.id, Message.workspace_id == ws,
                                              Message.direction == "out").order_by(Message.created_at.desc()).limit(1))
        reply = db.scalar(select(Reply).where(Reply.company_id == co.id, Reply.workspace_id == ws)
                          .order_by(Reply.created_at.desc()).limit(1))
        stage = ("Replied" if reply else msg.status if msg else "Approved" if draft and draft.status == "Approved"
                 else "Draft" if draft else "No draft")
        rows.append({"lead_id": co.id, "name": co.name, "lead_status": co.status, "stage": stage,
                     "draft_id": draft.id if draft else None, "draft_status": draft.status if draft else None,
                     "subject": draft.subject if draft else None,
                     "message_id": msg.id if msg else None, "to_email": msg.to_email if msg else "",
                     "sent_at": msg.sent_at if msg else None, "error": msg.error if msg else None,
                     "reply_label": reply.label if reply else None})
    counts = {k: sum(1 for r in rows if r["stage"] == k) for k in ("No draft", "Draft", "Approved", "Queued", "Sent", "Failed", "Replied")}
    return {"campaign": _out(db, c).model_dump(), "rows": sorted(rows, key=lambda r: r["name"].lower()), "counts": counts}


class CampaignSendIn(BaseModel):
    recipients: dict[str, EmailStr] = Field(min_length=1, description="lead id -> address to send its approved email to")


@router.post("/campaigns/{cid}/send")
def campaign_send(cid: str, data: CampaignSendIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """Queue the approved email of each given lead, then start sending (60 s gap and daily limit still apply)."""
    c = _campaign(db, user, cid)
    if c.status != "Active":
        raise AppError(409, "CAMPAIGN_NOT_ACTIVE", f"This campaign is {c.status.lower()}.", "Resume it first.")
    members = set(db.scalars(select(CampaignLead.company_id).where(CampaignLead.campaign_id == cid)))
    queued, skipped = 0, []
    for lead_id, email in data.recipients.items():
        if lead_id not in members:
            skipped.append({"lead_id": lead_id, "reason": "not in this campaign"})
            continue
        d = db.scalar(select(EmailDraft).where(EmailDraft.company_id == lead_id, EmailDraft.workspace_id == user.workspace_id,
                                               EmailDraft.status == "Approved").order_by(EmailDraft.created_at.desc()).limit(1))
        if not d:
            skipped.append({"lead_id": lead_id, "reason": "no approved email"})
            continue
        d.campaign_id = d.campaign_id or cid
        try:
            service.queue_draft(db, user.workspace_id, d, email)
            queued += 1
        except AppError as e:
            db.rollback()
            skipped.append({"lead_id": lead_id, "reason": e.message})
    return {"queued": queued, "skipped": skipped}


@router.post("/messages/{mid}/retry", response_model=None)
def retry_message(mid: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """Put a failed email back in the queue (for example after fixing the email settings)."""
    m = db.scalar(select(Message).where(Message.id == mid, Message.workspace_id == user.workspace_id))
    if not m:
        raise not_found("message")
    if m.status != "Failed":
        raise AppError(409, "NOT_FAILED", "Only failed emails can be retried.")
    m.status, m.attempts, m.error = "Queued", 0, None
    db.commit()
    return {"ok": True}


# ---------- SMTP settings ----------
class SmtpIn(BaseModel):
    # Copy-paste from Mailtrap often adds a space; " b452004f39d6e4" made every login fail (lab PC, Dec 11).
    model_config = ConfigDict(str_strip_whitespace=True)
    host: str = Field(min_length=1)
    port: int = Field(default=587, ge=1, le=65535)
    username: str = ""
    password: str | None = Field(default=None, description="Leave empty to keep the saved password.")
    use_tls: bool = True
    sender_name: str = Field(min_length=1)
    sender_email: EmailStr
    company_address: str = ""
    daily_limit: int = Field(default=50, ge=1, le=500)
    # Reading replies (IMAP, Sprint 5.8). Empty username/password = same login as SMTP.
    imap_enabled: bool = False
    imap_host: str = ""
    imap_port: int = Field(default=993, ge=1, le=65535)
    imap_username: str = ""
    imap_password: str | None = Field(default=None, description="Leave empty to keep the saved one (or to use the SMTP password).")


class SmtpOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    host: str
    port: int
    username: str
    use_tls: bool
    sender_name: str
    sender_email: str
    company_address: str
    daily_limit: int
    password_set: bool = False
    imap_enabled: bool = False
    imap_host: str = ""
    imap_port: int = 993
    imap_username: str = ""
    imap_password_set: bool = False
    imap_checked_at: datetime | None = None
    imap_error: str | None = None
    sandbox: bool = False  # True: a test server, emails never reach real inboxes


@router.get("/settings/smtp", response_model=SmtpOut | None)
def get_smtp(db: Session = Depends(get_db), user: CurrentUser = Depends(require_admin)):
    ms = db.scalar(select(MailSettings).where(MailSettings.workspace_id == user.workspace_id))
    return None if not ms else _smtp_out(ms)


def _smtp_out(ms: MailSettings) -> SmtpOut:
    from app.gateway.mail import is_sandbox
    return SmtpOut.model_validate(ms).model_copy(update={"password_set": bool(ms.password_enc), "sandbox": is_sandbox(ms.host),
                                                        "imap_password_set": bool(ms.imap_password_enc)})


@router.put("/settings/smtp", response_model=SmtpOut)
def save_smtp(data: SmtpIn, db: Session = Depends(get_db), user: CurrentUser = Depends(require_admin)):
    ms = db.scalar(select(MailSettings).where(MailSettings.workspace_id == user.workspace_id)) \
        or MailSettings(workspace_id=user.workspace_id)
    if ms.imap_host and (data.imap_host != ms.imap_host or data.imap_username != ms.imap_username):
        ms.imap_last_uid = 0  # another mailbox: start reading it from the beginning
    for k, v in data.model_dump(exclude={"password", "imap_password"}).items():
        setattr(ms, k, v)
    if data.password:
        ms.password_enc = encrypt(data.password)  # never stored or returned in plain text
    if data.imap_password:
        ms.imap_password_enc = encrypt(data.imap_password)
    db.add(ms)
    db.commit()
    return _smtp_out(ms)


class TestIn(BaseModel):
    to_email: EmailStr


@router.post("/settings/smtp/test")
def test_smtp(data: TestIn, db: Session = Depends(get_db), user: CurrentUser = Depends(require_admin)):
    ms = db.scalar(select(MailSettings).where(MailSettings.workspace_id == user.workspace_id))
    if not ms:
        raise AppError(409, "SMTP_MISSING", "Save your SMTP settings first.")
    try:
        service._smtp_sender(ms)(data.to_email, "Leadora test email", "Your Leadora email settings work.")
    except Exception as e:
        raise AppError(400, "SMTP_FAILED", f"Could not send: {e}", "Check host, port, username and password.")
    return {"ok": True}


# ---------- sending ----------
class SendIn(BaseModel):
    to_email: EmailStr


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    company_id: str
    draft_id: str | None
    direction: str
    to_email: str
    subject: str
    body: str
    status: str
    error: str | None
    sent_at: datetime | None
    created_at: datetime


@router.post("/drafts/{draft_id}/send", response_model=MessageOut, status_code=202)
def send_draft(draft_id: str, data: SendIn, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    d = db.scalar(select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.workspace_id == user.workspace_id))
    if not d:
        raise not_found("draft")
    return service.queue_draft(db, user.workspace_id, d, data.to_email)


@router.post("/messages/process")
def process_now(db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """Send queued emails now (the scheduler also does this every minute)."""
    return service.process_queue(db, user.workspace_id)


@router.get("/leads/{lead_id}/messages", response_model=list[MessageOut])
def lead_messages(lead_id: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    return list(db.scalars(select(Message).where(Message.company_id == lead_id, Message.workspace_id == user.workspace_id)
                           .order_by(Message.created_at)))


# ---------- follow-ups ----------
class FollowUpOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    company_id: str
    step: int
    due_at: datetime
    status: str
    company_name: str = ""


@router.get("/follow-ups", response_model=list[FollowUpOut])
def follow_ups(due: str | None = None, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    from app.core.db import utcnow
    q = select(FollowUp, Company.name).join(Company, Company.id == FollowUp.company_id).where(
        FollowUp.workspace_id == user.workspace_id, FollowUp.status == "Open")
    rows = db.execute(q.order_by(FollowUp.due_at)).all()
    out = [FollowUpOut.model_validate(f).model_copy(update={"company_name": n}) for f, n in rows]
    if due == "today":
        now = utcnow()
        out = [f for f in out if service.aware(f.due_at) <= now]
    return out


@router.post("/follow-ups/{fid}/done", response_model=FollowUpOut)
def follow_up_done(fid: str, db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    f = db.scalar(select(FollowUp).where(FollowUp.id == fid, FollowUp.workspace_id == user.workspace_id))
    if not f:
        raise not_found("follow-up")
    f.status = "Done"
    db.commit()
    return f


# ---------- public unsubscribe link (FR-M08-05) ----------
public = APIRouter(tags=["Public"])


@public.get("/unsubscribe/{token}", response_class=HTMLResponse)
def unsubscribe(token: str, db: Session = Depends(get_db)):
    s = get_settings()
    try:
        data = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
        assert data.get("p") == "unsub"
    except (JWTError, AssertionError):
        return HTMLResponse("<p>This link is not valid.</p>", status_code=400)
    service.add_opt_out(db, data["ws"], data["email"], "Unsubscribe link")
    db.commit()
    return "<p>You have been unsubscribed. You will not receive further emails from this sender.</p>"


@router.post("/follow-ups/run")
def run_followups(db: Session = Depends(get_db), user: CurrentUser = Depends(current_user)):
    """Write the follow-up drafts that are due now (the scheduler also does this every 15 minutes)."""
    from app.modules.campaigns.sequences import draft_due_followups
    return {"drafted": draft_due_followups(db, user.workspace_id)}
