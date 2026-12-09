"""Sprint 4 tests: campaigns, sending (M08), replies (M09), dashboard (M10)."""
from sqlalchemy import select

from app.agents.replies.classifier import Classification
from app.core.db import SessionLocal
from app.main import app
from app.modules.campaigns import service
from app.modules.campaigns.models import MailSettings
from app.modules.replies.router import get_classifier
from tests.conftest import register
from tests.test_outreach import PROFILE, first_draft, setup

SMTP = {"host": "sandbox.smtp.mailtrap.io", "port": 587, "username": "u", "password": "secret-pass",
        "sender_name": "Sara Malik", "sender_email": "sara@nexasoft.example.com", "company_address": "Lahore, Pakistan",
        "daily_limit": 2}
TO = "info@sample-hospital.example.com"


class FakeSMTP:
    def __init__(self, fail=False):
        self.sent, self.fail = [], fail

    def __call__(self, to, subject, body):
        if self.fail:
            raise ConnectionError("SMTP down")
        self.sent.append((to, subject, body))
        return f"<{len(self.sent)}@test>"


def approved_draft(client):
    h, lead = setup(client)
    client.put("/api/v1/profile", headers=h, json=PROFILE)
    d = first_draft(client, h, lead)
    d = client.post(f"/api/v1/drafts/{d['id']}/regenerate", headers=h, json={}).json()
    d = client.post(f"/api/v1/drafts/{d['id']}/approve", headers=h).json()
    assert d["status"] == "Approved"
    return h, lead, d


def ws_of(client, h):
    return client.get("/api/v1/me", headers=h).json()["workspace_id"]


def process(client, h, smtp):
    db = SessionLocal()
    try:
        return service.process_queue(db, ws_of(client, h), sender=smtp, sleep=lambda s: None)
    finally:
        db.close()


def test_smtp_password_encrypted_and_hidden(client):
    h = register(client)
    r = client.put("/api/v1/settings/smtp", headers=h, json=SMTP).json()
    assert "password" not in r and r["password_set"] is True
    db = SessionLocal()
    ms = db.scalar(select(MailSettings))
    assert ms.password_enc and "secret-pass" not in ms.password_enc
    db.close()


def test_cannot_send_unapproved_or_without_smtp(client):
    try:
        h, lead = setup(client)
        client.put("/api/v1/profile", headers=h, json=PROFILE)
        d = first_draft(client, h, lead)  # NeedsFix
        r = client.post(f"/api/v1/drafts/{d['id']}/send", headers=h, json={"to_email": TO})
        assert r.status_code == 409 and r.json()["error"]["code"] == "DRAFT_NOT_APPROVED"
    finally:
        app.dependency_overrides.clear()


def test_send_flow_footer_followup_and_no_double_send(client):
    try:
        h, lead, d = approved_draft(client)
        r = client.post(f"/api/v1/drafts/{d['id']}/send", headers=h, json={"to_email": TO})
        assert r.status_code == 409 and r.json()["error"]["code"] == "SMTP_MISSING"
        client.put("/api/v1/settings/smtp", headers=h, json=SMTP)
        m = client.post(f"/api/v1/drafts/{d['id']}/send", headers=h, json={"to_email": TO}).json()
        assert m["status"] == "Queued" and "unsubscribe" in m["body"] and "Lahore, Pakistan" in m["body"]
        again = client.post(f"/api/v1/drafts/{d['id']}/send", headers=h, json={"to_email": TO})
        assert again.status_code == 409
        smtp = FakeSMTP()
        assert process(client, h, smtp)["sent"] == 1 and len(smtp.sent) == 1
        assert process(client, h, smtp)["sent"] == 0  # nothing re-sent
        msgs = client.get(f"/api/v1/leads/{lead['id']}/messages", headers=h).json()
        assert msgs[0]["status"] == "Sent"
        assert client.get(f"/api/v1/drafts/{d['id']}", headers=h).json()["status"] == "Sent"
        assert client.get(f"/api/v1/leads/{lead['id']}", headers=h).json()["status"] == "Contacted"
        assert len(client.get("/api/v1/follow-ups", headers=h).json()) == 1
    finally:
        app.dependency_overrides.clear()


def test_failed_send_retries_then_fails(client):
    try:
        h, lead, d = approved_draft(client)
        client.put("/api/v1/settings/smtp", headers=h, json=SMTP)
        client.post(f"/api/v1/drafts/{d['id']}/send", headers=h, json={"to_email": TO})
        bad = FakeSMTP(fail=True)
        for _ in range(3):
            process(client, h, bad)
        m = client.get(f"/api/v1/leads/{lead['id']}/messages", headers=h).json()[0]
        assert m["status"] == "Failed" and "SMTP down" in m["error"]
    finally:
        app.dependency_overrides.clear()


def test_unsubscribe_link_blocks_future_sends(client):
    try:
        h, lead, d = approved_draft(client)
        client.put("/api/v1/settings/smtp", headers=h, json=SMTP)
        m = client.post(f"/api/v1/drafts/{d['id']}/send", headers=h, json={"to_email": TO}).json()
        link = next(w for w in m["body"].split() if "/unsubscribe/" in w)
        path = link[link.index("/api/v1/"):]
        assert client.get(path).status_code == 200
        assert process(client, h, FakeSMTP())["sent"] == 0  # queued message was blocked
        assert client.get(f"/api/v1/leads/{lead['id']}/messages", headers=h).json()[0]["status"] == "Blocked"
        assert client.get("/api/v1/unsubscribe/not-a-token").status_code == 400
    finally:
        app.dependency_overrides.clear()


def test_replies_rules_and_override(client):
    try:
        h, lead, d = approved_draft(client)
        client.put("/api/v1/settings/smtp", headers=h, json=SMTP)
        client.post(f"/api/v1/drafts/{d['id']}/send", headers=h, json={"to_email": TO})
        process(client, h, FakeSMTP())
        app.dependency_overrides[get_classifier] = lambda: (
            lambda t: Classification(label="Interested", confidence=0.9, rationale="Asks for a call."))
        r = client.post(f"/api/v1/leads/{lead['id']}/replies", headers=h, json={"text": "Sounds good, call me Tuesday."}).json()
        assert r["label"] == "Interested" and r["from_email"] == TO
        assert client.get(f"/api/v1/leads/{lead['id']}", headers=h).json()["status"] == "Interested"
        assert client.get("/api/v1/follow-ups", headers=h).json() == []  # reply stops follow-ups
        # rule-based unsubscribe, no LLM needed
        r2 = client.post(f"/api/v1/leads/{lead['id']}/replies", headers=h, json={"text": "Please remove me from your list"}).json()
        assert r2["label"] == "Unsubscribe"
        db = SessionLocal()
        assert service.is_opted_out(db, ws_of(client, h), TO)
        db.close()
        o = client.patch(f"/api/v1/replies/{r['id']}", headers=h, json={"label": "Not now"}).json()
        assert o["overridden"] is True and o["label"] == "Not now"
    finally:
        app.dependency_overrides.clear()


def test_dashboard_and_export(client):
    try:
        h, lead, d = approved_draft(client)
        client.post("/api/v1/icps/from-template/uae-healthcare", headers=h)
        c = client.post("/api/v1/campaigns", headers=h, json={"name": "UAE Q1"}).json()
        c = client.post(f"/api/v1/campaigns/{c['id']}/leads", headers=h, json={"lead_ids": [lead["id"]]}).json()
        assert c["lead_ids"] == [lead["id"]]
        f = client.get("/api/v1/dashboard/funnel", headers=h, params={"campaign_id": c["id"]}).json()
        counts = {s["stage"]: s["count"] for s in f["stages"]}
        assert counts["Leads"] == 1 and counts["Researched"] == 1 and counts["Approved"] == 1 and counts["Sent"] == 0
        s = client.get("/api/v1/dashboard/stats", headers=h).json()
        assert sum(s["tiers"].values()) == 1 and s["top_triggers"][0]["type"] == "new_facility"
        csv_text = client.get("/api/v1/leads-export.csv", headers=h).text
        assert csv_text.startswith("Company,") and "Sample Hospital Dubai" in csv_text
    finally:
        app.dependency_overrides.clear()
