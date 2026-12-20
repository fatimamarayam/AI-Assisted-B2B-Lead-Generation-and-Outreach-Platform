"""Sequences (auto follow-up drafts), sending window, ICP from a sentence, bulk contact search."""
from datetime import datetime, timedelta, timezone

from app.core.db import SessionLocal, utcnow
from app.main import app
from app.modules.campaigns.models import Campaign, FollowUp, Message
from app.modules.campaigns.sequences import draft_due_followups
from app.modules.campaigns.service import in_send_window
from app.modules.contacts.router import get_email_tools
from app.modules.icp.from_text import icp_from_text
from app.modules.leads.models import Company
from app.modules.outreach.models import EmailDraft
from tests.conftest import register
from tests.test_contacts import FakeTools


def test_send_window_uae_business_hours():
    c = Campaign(workspace_id="w", name="c", send_days=[0, 1, 2, 3, 4], send_start_hour=9, send_end_hour=17,
                 timezone="Asia/Dubai")
    mon_10_dubai = datetime(2026, 12, 21, 6, 0, tzinfo=timezone.utc)  # 10:00 in Dubai, Monday
    assert in_send_window(c, mon_10_dubai)
    assert not in_send_window(c, mon_10_dubai.replace(hour=14))  # 18:00 Dubai
    assert not in_send_window(c, mon_10_dubai - timedelta(days=1))  # Sunday
    assert in_send_window(Campaign(workspace_id="w", name="any"), mon_10_dubai)


def _sent_message(db, status="Contacted", days=None):
    co = Company(workspace_id="w2", name="Hosp", status=status)
    db.add(co)
    db.flush()
    camp = Campaign(workspace_id="w2", name="c", followup_days=days)
    db.add(camp)
    db.flush()
    m = Message(workspace_id="w2", company_id=co.id, campaign_id=camp.id, to_email="a@h.ae", subject="Patient portal",
                body="Hello, first email.", status="Sent", direction="out", idempotency_key=f"k-{co.id}")
    db.add(m)
    db.flush()
    db.add(FollowUp(workspace_id="w2", company_id=co.id, message_id=m.id, step=1, due_at=utcnow() - timedelta(hours=1)))
    db.commit()
    return co


def test_due_followup_becomes_review_draft():
    with SessionLocal() as db:
        co = _sent_message(db, days=[3])
        made = draft_due_followups(db, "w2", writer=lambda p: "Just checking whether a short call next week "
                                   "would help you review patient portal options for your clinics this quarter.")
        assert made == 1
        d = db.query(EmailDraft).filter_by(company_id=co.id).one()
        assert d.status == "ReadyForReview" and d.subject == "Re: Patient portal" and "short call" in d.body
        # LLM failure falls back to a safe template; replied leads get no follow-up
        co2 = _sent_message(db)
        assert draft_due_followups(db, "w2", writer=lambda p: 1 / 0) == 1
        assert "follow up" in db.query(EmailDraft).filter_by(company_id=co2.id).one().body
        co3 = _sent_message(db, status="Replied")
        assert draft_due_followups(db, "w2", writer=None) == 0
        assert db.query(FollowUp).filter_by(company_id=co3.id).one().status == "Cancelled"


def test_icp_from_text():
    d = icp_from_text("Private hospitals in Dubai and Abu Dhabi with 100+ beds and over 500 employees, "
                      "expanding or doing digital transformation, not government")
    by = {a["field"]: a for a in d["attributes"]}
    assert by["industry"]["values"][0] == "Hospital"
    assert by["location"]["values"] == ["Dubai", "Abu Dhabi"] and "United Arab Emirates" in by["location"]["countries"]
    assert by["beds"]["min"] == 100 and by["employees"]["min"] == 500
    assert by["ownership"]["values"][0] == "Private"
    assert set(by["tech_signals"]["values"]) == {"Digital transformation", "New facility"}
    assert d["exclusions"][0]["value"] == "Government"
    d = icp_from_text("SaaS companies in the GCC with 50-500 employees and $5M+ revenue")
    by = {a["field"]: a for a in d["attributes"]}
    assert by["employees"]["min"] == 50 and by["employees"]["max"] == 500 and by["revenue_usd"]["min"] == 5e6
    assert "Qatar" in by["location"]["countries"]
    assert icp_from_text("vets near me", llm=lambda p: "Veterinary")["attributes"][0]["values"] == ["Veterinary"]


def test_api_icp_text_campaign_sequence_and_bulk(client):
    h = register(client)
    r = client.post("/api/v1/icps/from-text", headers=h, json={"text": "private clinics in Sharjah"})
    assert r.status_code == 200 and r.json()["attributes"]
    saved = client.post("/api/v1/icps", headers=h, json=r.json())
    assert saved.status_code == 201
    c = client.post("/api/v1/campaigns", headers=h, json={"name": "Q1", "followup_days": [3, 7], "send_days": [0, 1, 2, 3, 4],
                    "send_start_hour": 9, "send_end_hour": 17, "timezone": "Asia/Dubai"}).json()
    assert c["followup_days"] == [3, 7] and c["timezone"] == "Asia/Dubai"
    assert client.post("/api/v1/campaigns", headers=h, json={"name": "x", "timezone": "Mars/Base"}).status_code == 422
    assert client.post("/api/v1/campaigns", headers=h, json={"name": "x", "followup_days": [0]}).status_code == 422
    assert client.patch(f"/api/v1/campaigns/{c['id']}", headers=h, json={"followup_days": [2]}).json()["followup_days"] == [2]
    assert client.post("/api/v1/follow-ups/run", headers=h).json() == {"drafted": 0}
    app.dependency_overrides[get_email_tools] = lambda: FakeTools()
    try:
        lead = client.post("/api/v1/leads", headers=h, json={"name": "Hosp", "website": "hosp.ae"}).json()
        job = client.post("/api/v1/contacts/bulk-domain-search", headers=h, json={"lead_ids": [lead["id"]]}).json()
        status = client.get(f"/api/v1/jobs/{job['id']}", headers=h).json()
        assert status["status"] == "Done" and status["items"][lead["id"]] == "Done: 2 emails"
    finally:
        app.dependency_overrides.pop(get_email_tools, None)
