"""FR-M04-05: the Discovery agent adds new ICP-matching companies, skips directories/news/lists/duplicates."""
from app.agents.research.graph import ResearchTools
from app.main import app
from app.modules.research.discovery import candidate, queries_from_icp
from app.modules.research.router import get_tools
from tests.conftest import register

HITS = [
    {"title": "Top 10 Hospitals in Dubai 2026", "url": "https://blog.example.com/top", "snippet": "hospital list"},
    {"title": "Sunrise Specialty Hospital - Dubai", "url": "https://www.sunrise-hospital.example.com/",
     "snippet": "A private hospital in Dubai with 120 beds."},
    {"title": "Hospital in Dubai", "url": "https://generic.example.com/", "snippet": "hospital"},
    {"title": "Gulf News | Hospital opens", "url": "https://gulfnews.com/x", "snippet": "hospital"},
    {"title": "Palm Clinic | Family Clinic", "url": "https://palmclinic.example.com/about", "snippet": "Family clinic in Sharjah."},
    {"title": "Atrium Health Hospital", "url": "https://atrium.example.org/", "snippet": "Hospital in Charlotte, NC"},
    {"title": "12 Hospitals in Charlotte, NC", "url": "https://carelist.example.com/", "snippet": "hospital Dubai"},
    {"title": "Sunrise Specialty Hospital careers", "url": "https://sunrise-hospital.example.com/jobs", "snippet": "hospital"},
    {"title": "Cafe Mocha", "url": "https://mocha.example.com", "snippet": "coffee"},
    {"title": "RAK Hospital", "url": "https://rakhospital.com", "snippet": "hospital"},
]
TOOLS = ResearchTools(search=lambda q, *a, **k: HITS, news=lambda q: [], fetch=lambda u: None, extract=lambda c, d: [])


def test_candidate_rules():
    words = ["hospital", "clinic"]
    assert candidate(HITS[0], words) is None  # list page
    assert candidate(HITS[1], words) == {"name": "Sunrise Specialty Hospital", "domain": "sunrise-hospital.example.com",
                                         "snippet": "A private hospital in Dubai with 120 beds."}
    assert candidate(HITS[2], words) is None  # a description, not a name
    assert candidate(HITS[3], words) is None  # news site
    assert candidate(HITS[8], words) is None  # not the ICP industry
    assert candidate(HITS[5], words, ["dubai", "uae"]) is None  # right industry, wrong country
    assert candidate(HITS[6], words, ["dubai"]) is None  # "12 Hospitals in ..." is a list page


def test_discover_endpoint_adds_new_leads_once(client):
    app.dependency_overrides[get_tools] = lambda: TOOLS
    try:
        h = register(client)
        client.post("/api/v1/icps/from-template/uae-healthcare", headers=h)
        client.post("/api/v1/leads", headers=h, json={"name": "RAK Hospital", "website": "https://www.rakhospital.com"})
        job = client.post("/api/v1/discover", headers=h, json={"limit": 5})
        assert job.status_code == 202
        status = client.get(f"/api/v1/jobs/{job.json()['id']}", headers=h).json()
        assert status["status"] == "Done" and status["done"] == 2
        leads = client.get("/api/v1/leads", headers=h).json()
        found = {l["domain"]: l for l in leads if l["origin"] == "Discovered"}
        assert set(found) == {"sunrise-hospital.example.com", "palmclinic.example.com"}
        assert found["palmclinic.example.com"]["name"] == "Palm Clinic"
        again = client.post("/api/v1/discover", headers=h, json={"limit": 5}).json()
        assert client.get(f"/api/v1/jobs/{again['id']}", headers=h).json()["done"] == 0  # no duplicates
    finally:
        app.dependency_overrides.clear()


def test_queries_from_icp():
    class I:
        attributes = [{"kind": "categorical", "field": "industry", "values": ["Hospital", "Clinic"]},
                      {"kind": "location", "field": "location", "values": ["Dubai"], "countries": ["UAE"]}]
    assert queries_from_icp(I()) == ["Hospital Dubai", "Clinic Dubai"]


def test_stats_has_per_campaign_rates(client):
    h = register(client)
    client.post("/api/v1/campaigns", headers=h, json={"name": "Q1 UAE"})
    st = client.get("/api/v1/dashboard/stats", headers=h).json()
    assert st["campaigns"] and st["campaigns"][0]["name"] == "Q1 UAE" and st["campaigns"][0]["reply_rate"] == 0.0


def test_discovered_names_are_company_names_not_page_titles():
    w = ["hospital", "health"]
    hit = lambda t, u: candidate({"title": t, "url": u, "snippet": "hospital in Abu Dhabi"}, w)  # noqa: E731
    assert hit("Our Network | Dubai Health", "https://dubaihealth.ae/network")["name"] == "Dubai Health"
    assert hit("Your Health Journey Starts Here", "https://uhs.ae/")["name"] == "UHS"
    assert hit("Sheikh Shakhbout Medical City - Abu Dhabi hospital", "https://www.ssmc.ae/")["name"] == \
        "Sheikh Shakhbout Medical City"
