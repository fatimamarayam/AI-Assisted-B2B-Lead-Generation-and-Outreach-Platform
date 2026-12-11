"""Sprint 5.0: SRS gaps closed (FR-M01-05 invites, FR-M01-06 reset, FR-M06-04 thresholds, FR-M08-01, FR-M05-07)."""
import re

from app.modules.auth import service as auth_service
from tests.conftest import register

API = "/api/v1"


def _capture(monkeypatch):
    sent = []
    monkeypatch.setattr(auth_service, "send_account_email", lambda db, ws, to, subject, body: sent.append((to, body)) or True)
    return sent


def _token(body):
    return re.search(r"token=([\w-]+)", body).group(1)


def test_password_reset_single_use_and_unlocks(client, monkeypatch):
    sent = _capture(monkeypatch)
    register(client)
    for _ in range(5):  # lock the account first (FR-M01-04)
        client.post(f"{API}/auth/login", json={"email": "sara@nexasoft.example.com", "password": "Wrong1234"})
    r = client.post(f"{API}/auth/forgot-password", json={"email": "sara@nexasoft.example.com"})
    assert r.status_code == 202 and len(sent) == 1
    # same answer for an unknown email, and no email (no account enumeration)
    assert client.post(f"{API}/auth/forgot-password", json={"email": "nobody@example.com"}).status_code == 202 and len(sent) == 1
    tok = _token(sent[0][1])
    assert client.post(f"{API}/auth/reset-password", json={"token": tok, "password": "short"}).status_code == 422
    r = client.post(f"{API}/auth/reset-password", json={"token": tok, "password": "NewPass123"})
    assert r.status_code == 200 and r.json()["access_token"]
    assert client.post(f"{API}/auth/reset-password", json={"token": tok, "password": "Other1234"}).status_code == 400
    assert client.post(f"{API}/auth/login", json={"email": "sara@nexasoft.example.com", "password": "NewPass123"}).status_code == 200


def test_invite_join_as_sales_user(client, monkeypatch):
    sent = _capture(monkeypatch)
    h = register(client)
    r = client.post(f"{API}/team/invites", headers=h, json={"email": "ali@nexasoft.example.com"})
    assert r.status_code == 201 and "accept-invite?token=" in r.json()["link"]
    tok = _token(sent[0][1])
    team = client.get(f"{API}/team", headers=h).json()
    assert len(team["members"]) == 1 and team["invites"][0]["email"] == "ali@nexasoft.example.com"
    r = client.post(f"{API}/auth/accept-invite", json={"token": tok, "name": "Ali", "password": "Joined123"})
    assert r.status_code == 201
    h2 = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = client.get(f"{API}/me", headers=h2).json()
    assert me["role"] == "sales" and me["workspace_name"] == "NexaSoft"
    assert client.post(f"{API}/team/invites", headers=h2, json={"email": "x@nexasoft.example.com"}).status_code == 403
    assert client.post(f"{API}/auth/accept-invite", json={"token": tok, "name": "Ali", "password": "Joined123"}).status_code == 400
    assert len(client.get(f"{API}/team", headers=h).json()["members"]) == 2


def test_workspace_thresholds_change_tiers(client):
    h = register(client)
    icp = client.post(f"{API}/icps/from-template/uae-healthcare", headers=h).json()
    lead = client.post(f"{API}/leads", headers=h, json={"name": "RAK Hospital", "industry": "Hospital", "city": "Ras Al Khaimah",
                                                     "country": "United Arab Emirates", "employees": 1200, "ownership": "Private"}).json()
    s1 = client.get(f"{API}/leads/{lead['id']}/score?icp_id={icp['id']}", headers=h).json()
    assert client.put(f"{API}/settings/scoring", headers=h, json={"hot_threshold": 60, "warm_threshold": 70}).status_code == 422
    assert client.put(f"{API}/settings/scoring", headers=h, json={"hot_threshold": s1["fit_score"] - 1, "warm_threshold": 10}).status_code == 200
    s2 = client.get(f"{API}/leads/{lead['id']}/score?icp_id={icp['id']}", headers=h).json()
    assert s2["fit_score"] == s1["fit_score"] and s2["tier"] == "Hot"
    assert client.get(f"{API}/settings/scoring", headers=h).json()["warm_threshold"] == 10


def test_remove_lead_from_campaign_and_delete_fact(client):
    h = register(client)
    lead = client.post(f"{API}/leads", headers=h, json={"name": "RAK Hospital"}).json()
    c = client.post(f"{API}/campaigns", headers=h, json={"name": "Q1"}).json()
    client.post(f"{API}/campaigns/{c['id']}/leads", headers=h, json={"lead_ids": [lead["id"]]})
    r = client.delete(f"{API}/campaigns/{c['id']}/leads/{lead['id']}", headers=h)
    assert r.status_code == 200 and r.json()["lead_ids"] == []
    f = client.post(f"{API}/leads/{lead['id']}/facts", headers=h,
                    json={"field": "city", "value": "Dubai", "source_url": "user"}).json()
    assert client.get(f"{API}/leads/{lead['id']}", headers=h).json()["city"] == "Dubai"
    assert client.delete(f"{API}/leads/{lead['id']}/facts/{f['id']}", headers=h).status_code == 204
    assert client.get(f"{API}/leads/{lead['id']}", headers=h).json()["city"] is None
    other = register(client, email="x@other.example.com", ws="Other")
    assert client.delete(f"{API}/leads/{lead['id']}/facts/{f['id']}", headers=other).status_code == 404


def test_group_level_staff_count_is_flagged():
    from app.agents.research.graph import employees_from, group_level
    assert group_level("RAK Hospital", "The group employs 650 people.")
    assert not group_level("Arabian Healthcare Group", "The group employs 650 people.")
    assert not group_level("RAK Hospital", "RAK Hospital has 650 staff.")
    f = employees_from("RAK Hospital", [{"url": "https://rakhospital.com/about",
                                         "text": "RAK Hospital is part of a group. The group employs 650 people."}], "rakhospital.com")
    assert f["value"] == "650" and f["event_type"] == "group_level"


def test_semantic_score_mixes_into_fitscore_and_falls_back(client, monkeypatch):
    from app.core.config import get_settings
    from app.modules.scoring import semantic
    monkeypatch.setattr(get_settings(), "semantic_scoring", True)
    calls = []

    def fake(text):  # tiny bag-of-words embedder: shared words -> similar vectors
        calls.append(text)
        vocab = ["patient", "portal", "hospital", "telemedicine", "software", "systems", "digital"]
        return [float(text.lower().count(w)) + 0.01 for w in vocab]
    semantic.set_embedder(fake)
    try:
        h = register(client)
        client.put(f"{API}/profile", headers=h, json={"company_name": "NexaSoft", "services": ["Patient portals", "Hospital systems"]})
        icp = client.post(f"{API}/icps/from-template/uae-healthcare", headers=h).json()
        lead = client.post(f"{API}/leads", headers=h, json={"name": "RAK Hospital", "industry": "Hospital", "city": "Dubai"}).json()
        s0 = client.get(f"{API}/leads/{lead['id']}/score?icp_id={icp['id']}", headers=h).json()
        assert s0["semantic_score"] is None  # only a name and city: not enough text, rule score only
        client.post(f"{API}/leads/{lead['id']}/facts", headers=h, json={"field": "description", "source_url": "user",
                    "value": "Tertiary hospital offering telemedicine and a patient portal for digital care."})
        s1 = client.get(f"{API}/leads/{lead['id']}/score?icp_id={icp['id']}", headers=h).json()
        assert 0 < s1["semantic_score"] <= 100
        assert abs(s1["fit_score"] - round(0.6 * s1["rule_score"] + 0.4 * s1["semantic_score"], 2)) < 0.01
        n = len(calls)
        s2 = client.get(f"{API}/leads/{lead['id']}/score?icp_id={icp['id']}", headers=h).json()
        assert s2["fit_score"] == s1["fit_score"] and len(calls) == n  # cached: deterministic, no new embedding calls
        semantic.set_embedder(lambda t: (_ for _ in ()).throw(ConnectionError("no ollama")))
        client.post(f"{API}/leads/{lead['id']}/facts", headers=h, json={"field": "need_signal", "value": "New wing", "source_url": "user"})
        s3 = client.get(f"{API}/leads/{lead['id']}/score?icp_id={icp['id']}", headers=h).json()
        assert s3["semantic_score"] is None and s3["fit_score"] == s3["rule_score"]  # model down: rule score only
    finally:
        semantic.set_embedder(None)


def test_sub_industry_counts_for_industry_match(client):
    h = register(client)
    icp = client.post(f"{API}/icps/from-template/uae-healthcare", headers=h).json()
    lead = client.post(f"{API}/leads", headers=h, json={"name": "RAK Hospital", "industry": "Healthcare"}).json()
    def industry_points():
        s = client.get(f"{API}/leads/{lead['id']}/score?icp_id={icp['id']}", headers=h).json()
        return s["fit_score"], next((r for r in s["reasons"] if r["attribute"] == "industry"), None)
    before, r0 = industry_points()
    assert r0 is None or r0["points"] < 20  # "Healthcare" alone is only a related value (half match)
    client.post(f"{API}/leads/{lead['id']}/facts", headers=h, json={"field": "sub_industry", "value": "Tertiary Care Hospital", "source_url": "user"})
    after, r1 = industry_points()
    assert after > before and (r1 is None or r1["points"] > r0["points"])


def test_writer_retries_when_it_claims_the_prospects_service():
    from app.agents.outreach.graph import OutreachTools, build_graph
    from app.agents.outreach.schema import Draft, Need
    seen = []

    def write(lead, needs, seller, tone, instruction):
        seen.append(instruction)
        bad = "Our software provides expert consultations and follow-up care to remote patients. " if len(seen) == 1 else ""
        return Draft(subject="Patient portal idea for RAK Hospital", facts_used=["f1"],
                     body="Dear RAK Hospital team, As a hospital offering telemedicine, you may benefit from patient portals. " + bad
                          + "NexaSoft builds patient portals that connect care teams. " * 3 + "Would you be open to a 15-minute call next week?")
    lead = {"name": "RAK Hospital", "facts": [{"id": "f1", "field": "tech_signal", "value": "telemedicine services",
            "quote": "We provide expert consultations and follow-up care to remote patients through telemedicine."}]}
    analyse = lambda l, s: [Need(need="Connect remote care", evidence_fact_id="f1", matching_service="Patient portals")]  # noqa: E731
    out = build_graph(OutreachTools(analyse=analyse, write=write)).invoke(
        {"lead": lead, "seller": {"company_name": "NexaSoft", "services": ["Patient portals"]}}, {"configurable": {"thread_id": "t54"}})
    assert len(seen) >= 2 and "never say we provide" in seen[1]
    assert out["status"] == "ReadyForReview"


def test_aggregator_staff_count_is_an_estimate_and_not_quoted_in_email():
    from app.agents.outreach.graph import OutreachTools, build_graph
    from app.agents.outreach.schema import Draft, Need
    from app.agents.research.graph import is_estimate_source
    assert is_estimate_source("https://www.reveliolabs.com/companies/rak-hospital")
    assert not is_estimate_source("https://rakhospital.com/about")
    seen = []

    def write(lead, needs, seller, tone, instruction):
        seen.append(instruction)
        staff = "As a tertiary care hospital, you serve 1,128 employees. " if len(seen) == 1 else "As a tertiary care hospital offering telemedicine, "
        return Draft(subject="Patient portal idea for RAK Hospital", facts_used=["f2"],
                     body="Dear RAK Hospital team, " + staff + "you may benefit from patient portals for telemedicine services. "
                          + "NexaSoft builds patient portals for care teams. " * 3 + "Would you be open to a 15-minute call next week?")
    lead = {"name": "RAK Hospital", "facts": [{"id": "f1", "field": "employees", "value": "1128", "quote": ""},
                                              {"id": "f2", "field": "tech_signal", "value": "telemedicine services", "quote": ""}]}
    analyse = lambda l, s: [Need(need="Connect remote care", evidence_fact_id="f1", matching_service="Patient portals"),  # noqa: E731
                            Need(need="Patient access online", evidence_fact_id="f2", matching_service="Patient portals")]
    out = build_graph(OutreachTools(analyse=analyse, write=write)).invoke(
        {"lead": lead, "seller": {"company_name": "NexaSoft", "services": ["Patient portals"]}}, {"configurable": {"thread_id": "t55"}})
    assert out["needs"][0]["evidence_fact_id"] == "f2"  # the staff count is weak evidence
    assert any("employee count" in i for i in seen) and "1,128" not in out["body"]


def test_your_group_is_about_them_and_multi_site_needs_a_fact():
    from app.agents.outreach.checker import check_multi_site, check_sender_claims
    facts = ["Arabian Healthcare Group owns RAK Hospital", "Tertiary Care Hospital"]
    body = "NexaSoft specialises in software that can connect patient data across your group's hospitals."
    assert check_sender_claims(body, facts, ["Patient portals", "Healthcare data integration"], "NexaSoft") == []
    assert check_multi_site(body, [{"field": "sub_industry", "value": "Tertiary Care Hospital", "quote": ""}])
    assert check_multi_site(body, [{"field": "description", "value": "The group runs 4 hospitals in the UAE", "quote": ""}]) == []
    assert check_multi_site("We help your hospital connect patient data.", []) == []


def test_group_level_staff_count_does_not_set_company_size(db_session=None):
    from app.modules.leads.models import Company
    from app.modules.research.models import Fact
    from app.modules.research.service import apply_facts_to_company
    c = Company(workspace_id="w", name="RAK Hospital", tech_signals=[], agent_fields=[])
    group = Fact(workspace_id="w", company_id="c", field="employees", value="650", source_url="https://forbes.com/x",
                 quote="The group employs 650 people.", event_type="group_level", origin="agent")
    apply_facts_to_company(c, [group])
    assert c.employees is None  # unknown, so the score asks for research instead of using the group's size
    own = Fact(workspace_id="w", company_id="c", field="employees", value="1128", source_url="https://reveliolabs.com/x",
               quote="RAK Hospital LLC has approximately 1,128 total employees", event_type="estimate", origin="agent")
    apply_facts_to_company(c, [group, own])
    assert c.employees == 1128


def test_eval3_vice_president_is_not_top_and_surname_is_completed():
    from app.agents.research.graph import full_name, top_decision_maker
    assert not top_decision_maker("Siddharth Nag - Senior Vice President")
    assert not top_decision_maker("Jane Roe - Deputy CEO")
    assert top_decision_maker("John Quisel - CEO")
    assert full_name("Hein - CEO", "Mediclinic Middle East CEO Hein van Eck said") == "Hein van Eck - CEO"
    assert full_name("Hein - CEO", "CEO Hein said today") is None  # a surname alone is dropped
    assert full_name("Dr Haider Al Enzi - CEO", "") == "Dr Haider Al Enzi - CEO"


def test_eval3_country_from_city_and_industry_from_name():
    from app.agents.research.graph import country_from_city, industry_from_name
    hints = [{"field": "country", "values": ["United Arab Emirates", "UAE"],
              "canonical": {"United Arab Emirates": "United Arab Emirates", "UAE": "United Arab Emirates"}},
             {"field": "industry", "values": ["Hospital", "Clinic", "Healthcare"]}]
    city = {"field": "city", "value": "Dubai", "quote": "Based in Dubai.", "source_url": "u", "event_type": None}
    assert country_from_city(city, hints)["value"] == "United Arab Emirates"
    assert country_from_city({**city, "value": "Atlantis"}, hints) is None
    assert industry_from_name("Aster Clinics", hints) == "Clinic"
    assert industry_from_name("Mediclinic Middle East", hints) is None  # 'clinic' inside a word does not count


def test_eval3_checkable_precision_ignores_extras():
    from evaluation.evaluate import FieldScore
    s = FieldScore(manual=5, agent=9, correct=2, both=4)
    assert round(s.precision, 2) == 0.22 and s.checked_precision == 0.5


def test_restart_marks_stuck_drafts_and_jobs_failed():
    from app.core.db import SessionLocal
    from app.core.recovery import recover_interrupted
    from app.modules.outreach.models import EmailDraft
    from app.modules.research.models import Job
    with SessionLocal() as db:
        db.add_all([EmailDraft(workspace_id="w", company_id="c", status="Generating"),
                    EmailDraft(workspace_id="w", company_id="c", status="ReadyForReview"),
                    Job(workspace_id="w", type="research", status="Running"),
                    Job(workspace_id="w", type="research", status="Done")])
        db.commit()
        assert recover_interrupted(db) == 2
        assert sorted(d.status for d in db.query(EmailDraft)) == ["Failed", "ReadyForReview"]
        assert sorted(j.status for j in db.query(Job)) == ["Done", "Failed"]
