"""Outreach tests (M02 profile, M07 drafts with human approval). Fake LLM tools."""
from app.agents.outreach.checker import check_claims
from app.agents.outreach.graph import OutreachTools
from app.agents.outreach.schema import Draft, Need
from app.main import app
from app.modules.outreach import service
from app.modules.outreach.router import get_outreach_tools
from app.modules.research.router import get_tools
from tests.conftest import register
from tests.test_research import TOOLS as RESEARCH_TOOLS

PROFILE = {"company_name": "NexaSoft Solutions", "services": ["Hospital information systems", "Patient portals"],
           "value_proposition": "We build software for hospitals.", "tone": "consultative", "sender_name": "Sara Malik",
           "proof_points": [{"title": "HIS rollout", "industry": "Healthcare", "result": "cut admin time by 30%"}]}


FILLER = (" We help private hospitals in the region run smoother patient journeys, from admission to billing,"
          " with software that fits their existing teams. Would a short call next week be useful for you?")


class FakeLLM:
    def __init__(self):
        self.calls = 0

    def analyse(self, lead, seller):
        f = next(x for x in lead["facts"] if x["field"] == "trigger_event")
        return [Need(need="Systems for the new wing", evidence_fact_id=f["id"], matching_service="Hospital information systems")]

    def write(self, lead, needs, seller, tone, instruction):
        self.calls += 1
        f = next(x for x in lead["facts"] if x["field"] == "trigger_event")
        if self.calls == 1:  # first draft invents a number -> must be flagged
            return Draft(subject="Your 900-bed expansion", body="Congratulations on 900 new beds in the new wing in 2026." + FILLER, facts_used=[f["id"]])
        return Draft(subject="Your new wing", body=f"Congratulations on the 150-bed wing in 2026. We {tone} help." + FILLER,
                     facts_used=[f["id"], "not-a-real-id"])


def setup(client):
    llm = FakeLLM()
    app.dependency_overrides[get_tools] = lambda: RESEARCH_TOOLS
    app.dependency_overrides[get_outreach_tools] = lambda: OutreachTools(analyse=llm.analyse, write=llm.write)
    h = register(client)
    lead = client.post("/api/v1/leads", headers=h, json={"name": "Sample Hospital Dubai"}).json()
    client.post("/api/v1/research", headers=h, json={"lead_ids": [lead["id"]]})
    return h, lead


def first_draft(client, h, lead):
    job = client.post("/api/v1/drafts", headers=h, json={"lead_ids": [lead["id"]]})
    assert job.status_code == 202, job.text
    return client.get("/api/v1/drafts", headers=h, params={"lead_id": lead["id"]}).json()[0]


def test_checker():
    assert check_claims("Hi", "You opened 150 beds in 2026", ["150-bed wing 2026"], []) == []
    assert len(check_claims("Hi", "You have 1,200 staff and 40% growth", ["1,200 staff"], [])) == 1


def test_profile_required_and_saved(client):
    try:
        h, lead = setup(client)
        r = client.post("/api/v1/drafts", headers=h, json={"lead_ids": [lead["id"]]})
        assert r.status_code == 409 and r.json()["error"]["code"] == "PROFILE_MISSING"
        assert client.put("/api/v1/profile", headers=h, json=PROFILE).status_code == 200
        assert client.get("/api/v1/profile", headers=h).json()["services"] == PROFILE["services"]
    finally:
        app.dependency_overrides.clear()


def test_full_review_flow(client):
    try:
        h, lead = setup(client)
        client.put("/api/v1/profile", headers=h, json=PROFILE)
        d = first_draft(client, h, lead)
        # invented number -> NeedsFix, cannot approve
        assert d["status"] == "NeedsFix" and "900" in d["unsupported"][0]
        assert d["needs"][0]["matching_service"] == "Hospital information systems"
        r = client.post(f"/api/v1/drafts/{d['id']}/approve", headers=h)
        assert r.status_code == 409 and r.json()["error"]["code"] == "DRAFT_NEEDS_FIX"
        # regenerate -> clean draft, unknown fact id filtered out
        d = client.post(f"/api/v1/drafts/{d['id']}/regenerate", headers=h, json={"tone": "formal"}).json()
        assert d["status"] == "ReadyForReview" and d["version"] == 2 and d["tone"] == "formal"
        assert "not-a-real-id" not in d["facts_used"]
        # user edit adding a made-up number -> back to NeedsFix
        d = client.put(f"/api/v1/drafts/{d['id']}", headers=h,
                       json={"subject": "Hi", "body": "We saved 75 hospitals money." + FILLER}).json()
        assert d["status"] == "NeedsFix" and d["history"][-1]["author"] == "user"
        d = client.put(f"/api/v1/drafts/{d['id']}", headers=h,
                       json={"subject": "Hi", "body": "Congratulations on the new wing." + FILLER}).json()
        assert d["status"] == "ReadyForReview"
        d = client.post(f"/api/v1/drafts/{d['id']}/approve", headers=h).json()
        assert d["status"] == "Approved" and d["approved_at"]
        assert len(d["history"]) == 4
        # approved drafts are locked
        r = client.put(f"/api/v1/drafts/{d['id']}", headers=h, json={"subject": "x", "body": "y"})
        assert r.status_code == 409
    finally:
        app.dependency_overrides.clear()


def test_resume_after_restart_uses_database(client, monkeypatch):
    from langgraph.checkpoint.memory import InMemorySaver
    try:
        h, lead = setup(client)
        client.put("/api/v1/profile", headers=h, json=PROFILE)
        d = first_draft(client, h, lead)
        d = client.post(f"/api/v1/drafts/{d['id']}/regenerate", headers=h, json={}).json()
        monkeypatch.setattr(service, "CHECKPOINTER", InMemorySaver())  # simulate server restart
        r = client.post(f"/api/v1/drafts/{d['id']}/reject", headers=h, json={"reason": "Not now"}).json()
        assert r["status"] == "Rejected" and r["reject_reason"] == "Not now"
    finally:
        app.dependency_overrides.clear()


def test_drafts_are_tenant_scoped(client):
    try:
        h, lead = setup(client)
        client.put("/api/v1/profile", headers=h, json=PROFILE)
        d = first_draft(client, h, lead)
        h2 = register(client, "b@two.example.com", "Two")
        assert client.get(f"/api/v1/drafts/{d['id']}", headers=h2).status_code == 404
        assert client.post(f"/api/v1/drafts/{d['id']}/approve", headers=h2).status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_short_body_needs_fix_and_research_first(client):
    try:
        h, lead = setup(client)
        client.put("/api/v1/profile", headers=h, json=PROFILE)
        bare = client.post("/api/v1/leads", headers=h, json={"name": "Not Researched Co"}).json()
        r = client.post("/api/v1/drafts", headers=h, json={"lead_ids": [bare["id"]]})
        assert r.status_code == 409 and r.json()["error"]["code"] == "RESEARCH_FIRST"
        d = first_draft(client, h, lead)
        d = client.post(f"/api/v1/drafts/{d['id']}/regenerate", headers=h, json={}).json()
        d = client.put(f"/api/v1/drafts/{d['id']}", headers=h, json={"subject": "Hi", "body": "Dear RAK Hospital team,"}).json()
        assert d["status"] == "NeedsFix" and "too short" in d["unsupported"][0]
    finally:
        app.dependency_overrides.clear()
