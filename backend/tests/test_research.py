"""Research agent tests with fake tools: no internet, no LLM (FR-M05-01..10)."""
import pytest

from app.agents.research.graph import ResearchTools, run_research
from app.agents.research.schema import ExtractedFact
from app.gateway.web import BlockedURL, fetch_text, is_blocked
from app.main import app
from app.modules.research.router import get_tools
from tests.conftest import register

ABOUT = ("Sample Hospital Dubai is a 300-bed private multi-specialty hospital in Dubai, United Arab Emirates. "
         "The hospital employs more than 1,500 staff. Dr Amal Example is the Chief Executive Officer.")
NEWS = "Sample Hospital Dubai announced a new 150-bed wing opening in 2026."


def fake_fetch(url):
    if "linkedin" in url:
        raise BlockedURL("blocked")
    if url.endswith("/about"):
        return ABOUT
    return None


def fake_search(q):
    if "official website" in q:
        return [{"title": "Sample Hospital", "url": "https://www.sample-hospital.example.com/", "snippet": "Home"}]
    return [{"title": "Profile", "url": "https://www.linkedin.com/company/x", "snippet": "should never be used"}][:0]


def fake_news(q):
    return [{"title": "New wing", "url": "https://news.example.com/a", "snippet": NEWS, "date": "2026-03-01"}]


def fake_extract(company, docs):
    return [
        ExtractedFact(field="industry", value="Hospital", source_url="https://sample-hospital.example.com/about",
                      quote="private multi-specialty hospital in Dubai"),
        ExtractedFact(field="city", value="Dubai", source_url="https://sample-hospital.example.com/about",
                      quote="hospital in Dubai, United Arab Emirates"),
        ExtractedFact(field="employees", value="1,500", source_url="https://sample-hospital.example.com/about",
                      quote="The hospital employs more than 1,500 staff."),
        ExtractedFact(field="decision_maker", value="Dr Amal Example - CEO",
                      source_url="https://sample-hospital.example.com/about",
                      quote="Dr Amal Example is the Chief Executive Officer."),
        ExtractedFact(field="trigger_event", value="New 150-bed wing in 2026", source_url="https://news.example.com/a",
                      quote="announced a new 150-bed wing opening in 2026", event_type="new_facility"),
        # hallucinated: quote not in any source -> must be dropped
        ExtractedFact(field="revenue_usd", value="$500M", source_url="https://sample-hospital.example.com/about",
                      quote="Annual revenue reached 500 million dollars."),
    ]


TOOLS = ResearchTools(search=fake_search, news=fake_news, fetch=fake_fetch, extract=fake_extract)


def test_graph_finds_site_and_drops_unsupported_facts():
    r = run_research("Sample Hospital Dubai", None, TOOLS)
    assert r["domain"] == "sample-hospital.example.com"
    fields = {f["field"] for f in r["facts"]}
    assert "revenue_usd" not in fields  # invented fact removed by verify step
    assert {"industry", "city", "employees", "decision_maker", "trigger_event"} <= fields
    assert r["dropped"] == 1
    assert all(f["source_url"] for f in r["facts"])


def test_no_sources_means_no_facts():
    empty = ResearchTools(search=lambda q: [], news=lambda q: [], fetch=lambda u: None, extract=fake_extract)
    r = run_research("Unknown Co", None, empty)
    assert r["facts"] == []


def test_linkedin_blocked_by_gateway():
    assert is_blocked("https://www.linkedin.com/company/x")
    assert is_blocked("https://lnkd.in/abc")
    assert not is_blocked("https://sample-hospital.example.com")
    with pytest.raises(BlockedURL):
        fetch_text("https://ae.linkedin.com/company/x")


def test_research_endpoint_saves_cited_facts_and_fills_profile(client):
    app.dependency_overrides[get_tools] = lambda: TOOLS
    try:
        h = register(client)
        lead = client.post("/api/v1/leads", headers=h, json={"name": "Sample Hospital Dubai"}).json()
        job = client.post("/api/v1/research", headers=h, json={"lead_ids": [lead["id"]]})
        assert job.status_code == 202
        status = client.get(f"/api/v1/jobs/{job.json()['id']}", headers=h).json()
        assert status["status"] == "Done" and status["done"] == 1
        updated = client.get(f"/api/v1/leads/{lead['id']}", headers=h).json()
        assert updated["status"] == "Researched"
        assert updated["industry"] == "Hospital" and updated["city"] == "Dubai" and updated["employees"] == 1500
        assert updated["domain"] == "sample-hospital.example.com"
        facts = client.get(f"/api/v1/leads/{lead['id']}/facts", headers=h).json()
        assert len(facts) == 7 and all(f["source_url"] and f["origin"] == "agent" for f in facts)  # +country derived from Dubai, +beds (300-bed) rule
    finally:
        app.dependency_overrides.clear()


def test_failed_lead_does_not_stop_job(client):
    def broken_extract(company, docs):
        raise RuntimeError("LLM not reachable")
    tools = ResearchTools(search=fake_search, news=fake_news, fetch=fake_fetch, extract=broken_extract)
    app.dependency_overrides[get_tools] = lambda: tools
    try:
        h = register(client)
        a = client.post("/api/v1/leads", headers=h, json={"name": "A"}).json()
        job = client.post("/api/v1/research", headers=h, json={"lead_ids": [a["id"], "missing-id"]}).json()
        status = client.get(f"/api/v1/jobs/{job['id']}", headers=h).json()
        assert status["failed"] == 2 and status["status"] == "Failed"
        assert "LLM not reachable" in status["items"][a["id"]]
    finally:
        app.dependency_overrides.clear()


def test_manual_fact_overrides_agent(client):
    app.dependency_overrides[get_tools] = lambda: TOOLS
    try:
        h = register(client)
        lead = client.post("/api/v1/leads", headers=h, json={"name": "Sample Hospital Dubai"}).json()
        client.post("/api/v1/research", headers=h, json={"lead_ids": [lead["id"]]})
        r = client.post(f"/api/v1/leads/{lead['id']}/facts", headers=h,
                        json={"field": "city", "value": "Abu Dhabi", "source_url": "phone call with company"})
        assert r.status_code == 201 and r.json()["origin"] == "user"
        assert client.get(f"/api/v1/leads/{lead['id']}", headers=h).json()["city"] == "Abu Dhabi"
    finally:
        app.dependency_overrides.clear()
