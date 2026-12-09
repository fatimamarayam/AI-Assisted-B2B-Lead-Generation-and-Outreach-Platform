"""Regression tests built from the real RAK Hospital run on the laptop (Dec 9)."""
from app.agents.outreach.graph import fact_appears
from app.agents.research.graph import ResearchTools, is_relevant, run_research
from app.agents.research.schema import ExtractedFact
from app.gateway.web import SiteRefused

HINTS = [{"field": "industry", "values": ["Hospital", "Healthcare"]},
         {"field": "country", "values": ["United Arab Emirates", "UAE"],
          "canonical": {"United Arab Emirates": "United Arab Emirates", "UAE": "United Arab Emirates"}},
         {"field": "city", "values": ["Dubai", "Ras Al Khaimah"]}]

OWLER = "RAK Hospital is a UAE-based healthcare organization that provides emergency and ambulatory care in Ras Al Khaimah."


def search(q):
    if "official website" in q:
        return [{"title": "RAK Hospital on Owler", "url": "https://www.owler.com/company/rakhospital", "snippet": "x"},
                {"title": "RAK Hospital", "url": "https://www.rakhospital.com/", "snippet": "Home"}]
    return [
        {"title": "RAK Hospital profile", "url": "https://www.owler.com/company/rakhospital", "snippet": OWLER},
        {"title": "RAK Ceramics annual report", "url": "https://rakceramics.example.com/a", "snippet": "RAK Ceramics revenue"},
        {"title": "RAF Hospital Cosford", "url": "https://en.wikipedia.org/wiki/RAF_Hospital_Cosford", "snippet": "RAF Hospital"},
        {"title": "Raza Siddiqui", "url": "https://razasiddiqui.example.net/", "snippet": "Raza Siddiqui is CEO of RAK Hospital."},
    ]


def refuse(url):
    raise SiteRefused("rakhospital.com refused automated access (HTTP 403)")


def extract(company, docs):
    urls = {d["url"] for d in docs}
    assert "https://rakceramics.example.com/a" not in urls and not any("wikipedia" in u for u in urls)
    return [ExtractedFact(field="description", value="UAE healthcare provider", quote="RAK Hospital is a UAE-based healthcare organization",
                          source_url="https://www.owler.com/company/rakhospital"),
            ExtractedFact(field="decision_maker", value="Raza Siddiqui - CEO", quote="Raza Siddiqui is CEO of RAK Hospital.",
                          source_url="https://razasiddiqui.example.net/")]


def test_rak_hospital_case():
    r = run_research("RAK Hospital", None, ResearchTools(search=search, news=lambda q: [], fetch=refuse, extract=extract), HINTS)
    assert r["domain"] == "rakhospital.com"  # directory site skipped
    assert any("blocks bots" in line for line in r["log"])
    fields = {f["field"]: f for f in r["facts"]}
    assert "decision_maker" not in fields  # personal website is not a trusted source
    assert fields["industry"]["value"] in ("Hospital", "Healthcare") and fields["industry"]["source_url"].startswith("https://")
    assert fields["country"]["value"] == "United Arab Emirates"
    assert fields["city"]["value"] == "Ras Al Khaimah"
    assert all(f["quote"] for f in r["facts"])


def test_relevance_and_fact_matching():
    assert is_relevant("RAK Hospital", "RAK Hospital opens new wing")
    assert not is_relevant("RAK Hospital", "RAK Ceramics results")
    assert not is_relevant("RAK Hospital", "RAF Hospital Cosford")
    assert fact_appears({"value": "New 150-bed wing in 2026"}, "Congratulations on the new 150-bed wing opening in 2026")
    assert not fact_appears({"value": "Accredited by JCI"}, "We build hospital software")


def test_search_failure_is_logged_not_hidden():
    from app.gateway.search import SearchUnavailable

    def down(q):
        raise SearchUnavailable("search failed (RatelimitException: 202 Ratelimit)")
    r = run_research("RAK Hospital", "rakhospital.com", ResearchTools(search=down, news=down, fetch=refuse, extract=extract), HINTS)
    assert any("Ratelimit" in line for line in r["log"]) and r["facts"] == []


def test_empty_run_keeps_earlier_facts(client):
    from app.main import app
    from app.modules.research.router import get_tools
    from tests.conftest import register
    from tests.test_research import TOOLS
    empty = ResearchTools(search=lambda q: [], news=lambda q: [], fetch=lambda u: None, extract=lambda c, d: [])
    try:
        h = register(client)
        lead = client.post("/api/v1/leads", headers=h, json={"name": "Sample Hospital Dubai"}).json()
        app.dependency_overrides[get_tools] = lambda: TOOLS
        client.post("/api/v1/research", headers=h, json={"lead_ids": [lead["id"]]})
        before = len(client.get(f"/api/v1/leads/{lead['id']}/facts", headers=h).json())
        app.dependency_overrides[get_tools] = lambda: empty
        client.post("/api/v1/research", headers=h, json={"lead_ids": [lead["id"]]})
        assert len(client.get(f"/api/v1/leads/{lead['id']}/facts", headers=h).json()) == before > 0
    finally:
        app.dependency_overrides.clear()
