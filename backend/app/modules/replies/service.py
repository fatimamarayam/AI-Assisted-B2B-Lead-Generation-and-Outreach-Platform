"""Reply handling (M09): rules after a reply, and reading replies from the mailbox (Sprint 5.8, FR-M09-01)."""
import logging
import re
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import func, select

from app.agents.replies.classifier import Classification, classify
from app.core.crypto import decrypt
from app.modules.campaigns.models import MailSettings, Message
from app.modules.campaigns.service import add_opt_out, cancel_followups
from app.modules.leads.models import Company
from app.modules.replies.models import Reply

log = logging.getLogger("leadora.replies")
Fetcher = Callable[..., list]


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


def match_sent_email(db, workspace_id: str, inc) -> Message | None:
    """Which of our sent emails does this answer? First by the email headers (In-Reply-To / References carry
    our Message-ID), then by the sender's address (the prospect replied from the address we wrote to)."""
    ids = [i.strip() for i in [inc.in_reply_to, *inc.references] if i and i.strip()]
    base = select(Message).where(Message.workspace_id == workspace_id, Message.direction == "out",
                                 Message.status == "Sent")
    if ids:
        m = db.scalar(base.where(Message.smtp_message_id.in_(ids)).order_by(Message.sent_at.desc()))
        if m:
            return m
    if inc.from_email:
        return db.scalar(base.where(func.lower(Message.to_email) == inc.from_email.lower())
                         .order_by(Message.sent_at.desc()))
    return None


_BOUNCE_FROM = ("mailer-daemon@", "postmaster@")
_BOUNCE_SUBJECT = ("delivery status notification", "undeliverable", "undelivered mail", "mail delivery failed",
                   "delivery failure", "returned mail", "failure notice")


def is_bounce(inc) -> bool:
    return inc.from_email.startswith(_BOUNCE_FROM) or any(w in (inc.subject or "").lower() for w in _BOUNCE_SUBJECT)


def mark_bounce(db, workspace_id: str, inc, own_address: str = "") -> Message | None:
    """FR-M08-04: a bounce notice marks our sent email 'Bounced' and stops its follow-ups.
    The notice names the failed address in its text ('wasn't delivered to x@y.com')."""
    sent = None
    ids = [i.strip() for i in [inc.in_reply_to, *inc.references] if i and i.strip()]
    base = select(Message).where(Message.workspace_id == workspace_id, Message.direction == "out",
                                 Message.status == "Sent")
    if ids:
        sent = db.scalar(base.where(Message.smtp_message_id.in_(ids)))
    if not sent:
        for addr in re.findall(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", inc.text or ""):
            if addr.lower() in (own_address.lower(), inc.from_email):
                continue
            sent = db.scalar(base.where(func.lower(Message.to_email) == addr.lower()).order_by(Message.sent_at.desc()))
            if sent:
                break
    if sent:
        sent.status, sent.error = "Bounced", f"Bounced: {(inc.subject or '')[:120]}"
        cancel_followups(db, sent.company_id)
        db.commit()
    return sent


def ingest(db, workspace_id: str, incoming: list, classifier=None, own_address: str = "") -> dict:
    """Turn new mailbox emails into labelled replies. Returns counts and the highest UID that is finished.
    Emails that answer none of our sent emails are ignored (newsletters, colleagues...)."""
    stats = {"new_replies": 0, "ignored": 0, "last_uid": None}
    for inc in sorted(incoming, key=lambda i: i.uid):
        key = inc.message_id or f"uid:{inc.uid}"
        if (own_address and inc.from_email == own_address.lower()) or \
                db.scalar(select(Reply.id).where(Reply.workspace_id == workspace_id, Reply.source_id == key)):
            stats["ignored"] += 1
            stats["last_uid"] = inc.uid
            continue
        if is_bounce(inc):
            stats["bounced"] = stats.get("bounced", 0) + bool(mark_bounce(db, workspace_id, inc, own_address))
            stats["last_uid"] = inc.uid
            continue
        sent = match_sent_email(db, workspace_id, inc)
        if not sent or not inc.text:
            stats["ignored"] += 1
            stats["last_uid"] = inc.uid
            continue
        c: Classification = classify(inc.text, classifier)  # an error stops here; the next check retries this email
        company = db.get(Company, sent.company_id)
        r = Reply(workspace_id=workspace_id, company_id=sent.company_id, message_id=sent.id,
                  from_email=inc.from_email, text=inc.text, label=c.label, confidence=c.confidence,
                  rationale=c.rationale, source="inbox", source_id=key)
        db.add(r)
        if company:
            apply_rules(db, company, r)
        db.commit()
        stats["new_replies"] += 1
        stats["last_uid"] = inc.uid
    return stats


def check_inbox(db, ms: MailSettings, fetch: Fetcher | None = None, classifier=None) -> dict:
    """Read the workspace mailbox once. Saves progress (last UID) and any error on the settings row."""
    if fetch is None:
        from app.gateway.imap import fetch_new as fetch
    user = ms.imap_username or ms.username
    password = decrypt(ms.imap_password_enc) if ms.imap_password_enc else decrypt(ms.password_enc or "")
    result = {"new_replies": 0, "ignored": 0, "error": None}
    try:
        incoming = fetch(ms.imap_host, ms.imap_port, user, password, after_uid=ms.imap_last_uid or 0)
        from app.gateway.llm import use_workspace_llm
        with use_workspace_llm(ms.workspace_id):
            stats = ingest(db, ms.workspace_id, incoming, classifier, own_address=ms.sender_email)
        result.update(new_replies=stats["new_replies"], ignored=stats["ignored"])
        if stats["last_uid"]:
            ms.imap_last_uid = stats["last_uid"]
        ms.imap_error = None
    except Exception as e:
        db.rollback()
        result["error"] = str(e)[:500]
        ms.imap_error = result["error"]
        log.warning("inbox check failed for workspace %s: %s", ms.workspace_id, e)
    ms.imap_checked_at = datetime.now(timezone.utc)
    db.commit()
    return result


def check_all_inboxes(db) -> None:
    for ms in db.scalars(select(MailSettings).where(MailSettings.imap_enabled.is_(True), MailSettings.imap_host != "")):
        check_inbox(db, ms)
