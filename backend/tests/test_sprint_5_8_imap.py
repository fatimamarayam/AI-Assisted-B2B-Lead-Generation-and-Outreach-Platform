"""Sprint 5.8: replies are read from the mailbox (IMAP) and labelled without anyone pasting them."""
from sqlalchemy import select

from app.agents.replies.classifier import Classification
from app.core.db import SessionLocal
from app.gateway.imap import Incoming, parse, reply_text
from app.main import app
from app.modules.campaigns.models import MailSettings, Message
from app.modules.replies.router import get_classifier
from app.modules.replies.service import check_inbox
from tests.test_sending import SMTP, TO, FakeSMTP, approved_draft, process

IMAP = {**SMTP, "imap_enabled": True, "imap_host": "imap.example.com", "imap_port": 993}
INTERESTED = lambda t: Classification(label="Interested", confidence=0.9, rationale="Asks for a call.")  # noqa: E731


def sent_email(client):
    h, lead, d = approved_draft(client)
    client.put("/api/v1/settings/smtp", headers=h, json=IMAP)
    client.post(f"/api/v1/drafts/{d['id']}/send", headers=h, json={"to_email": TO})
    process(client, h, FakeSMTP())
    db = SessionLocal()
    m = db.scalar(select(Message).where(Message.status == "Sent"))
    db.close()
    return h, lead, m


class FakeMailbox:
    def __init__(self, mails):
        self.mails, self.calls = mails, []

    def __call__(self, host, port, user, password, after_uid=0):
        self.calls.append((host, user, password, after_uid))
        return [m for m in self.mails if m.uid > after_uid]


def run_check(mailbox, classifier=INTERESTED):
    db = SessionLocal()
    try:
        ms = db.scalar(select(MailSettings))
        return check_inbox(db, ms, fetch=mailbox, classifier=classifier), ms.imap_last_uid
    finally:
        db.close()


def test_reply_is_matched_by_header_labelled_and_stops_followups(client):
    h, lead, m = sent_email(client)
    box = FakeMailbox([
        Incoming(uid=7, from_email="news@shop.example.com", subject="Sale!", message_id="<n1@shop>", text="50% off"),
        Incoming(uid=8, from_email="it@other-address.example.com", subject="Re: hello", message_id="<r1@hosp>",
                 in_reply_to=m.smtp_message_id, text="Sounds good, call me Tuesday."),
    ])
    result, last = run_check(box)
    assert result == {"new_replies": 1, "ignored": 1, "error": None} and last == 8
    assert box.calls[0][1] == "u" and box.calls[0][2] == "secret-pass"  # same login as SMTP when IMAP login is empty
    replies = client.get("/api/v1/replies", headers=h).json()
    assert len(replies) == 1 and replies[0]["label"] == "Interested" and replies[0]["source"] == "inbox"
    assert client.get(f"/api/v1/leads/{lead['id']}", headers=h).json()["status"] == "Interested"
    assert client.get("/api/v1/follow-ups", headers=h).json() == []
    # the next check starts after UID 8 and never stores the same email twice
    result, _ = run_check(box)
    assert result["new_replies"] == 0 and box.calls[-1][3] == 8


def test_reply_matched_by_sender_address_and_retried_after_llm_error(client):
    h, lead, m = sent_email(client)
    box = FakeMailbox([Incoming(uid=3, from_email=TO, subject="Re: your email", message_id="<r2@hosp>",
                                text="Not now, maybe next quarter.")])

    def down(_):
        raise ConnectionError("LLM not reachable")
    result, last = run_check(box, classifier=down)
    assert result["error"] and last == 0  # nothing lost: the email is read again next time
    result, last = run_check(box)
    assert result["new_replies"] == 1 and last == 3


def test_check_now_endpoint(client):
    h, lead, m = sent_email(client)
    try:
        app.dependency_overrides[get_classifier] = lambda: INTERESTED
        r = client.post("/api/v1/inbox/check", headers=h)
        assert r.status_code == 400 and r.json()["error"]["code"] == "IMAP_FAILED"  # imap.example.com does not exist
        s = client.get("/api/v1/settings/smtp", headers=h).json()
        assert s["imap_enabled"] and s["imap_error"] and s["imap_checked_at"]
    finally:
        app.dependency_overrides.clear()


def test_parse_and_strip_quoted_original():
    raw = (b"From: IT Manager <IT@Hospital.example.com>\r\nSubject: Re: Custom software\r\nMessage-ID: <abc@h>\r\n"
           b"In-Reply-To: <123@nexasoft>\r\nReferences: <000@x> <123@nexasoft>\r\nContent-Type: text/plain\r\n\r\n"
           b"Yes, please send a proposal.\r\n\r\nOn Tue, 10 Dec 2026, Sara Malik wrote:\r\n> Dear team,\r\n> ...\r\n")
    inc = parse(5, raw)
    assert inc.from_email == "it@hospital.example.com" and inc.in_reply_to == "<123@nexasoft>"
    assert inc.references == ["<000@x>", "<123@nexasoft>"]
    assert inc.text == "Yes, please send a proposal."
    assert reply_text("Thanks!\n> old line\nmore") == "Thanks!\nmore"


def test_bounce_notice_marks_message_bounced_and_is_not_a_reply(client):
    h, lead, m = sent_email(client)
    box = FakeMailbox([Incoming(uid=5, from_email="mailer-daemon@googlemail.com",
                                subject="Delivery Status Notification (Failure)", message_id="<b1@google>",
                                text=f"Your message wasn't delivered to {TO} because the address couldn't be found.")])
    result, last = run_check(box)
    assert result["new_replies"] == 0 and last == 5
    db = SessionLocal()
    assert db.get(Message, m.id).status == "Bounced"
    db.close()
    assert client.get("/api/v1/replies", headers=h).json() == []
    assert client.get("/api/v1/follow-ups", headers=h).json() == []
