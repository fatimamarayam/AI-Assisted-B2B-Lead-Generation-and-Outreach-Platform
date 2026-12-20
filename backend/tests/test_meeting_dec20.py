"""20 Dec supervisor meeting: source confidence levels and hospital attributes (region, beds, budget)."""
from app.agents.research.graph import beds_from
from app.agents.research.trust import source_confidence
from app.modules.scoring.service import estimate_budget, region_from_city
from tests.conftest import register


def test_confidence_levels():
    assert source_confidence("https://www.rakhospital.com/about", "rakhospital.com")[0] == "High"
    assert source_confidence("https://www.dha.gov.ae/x", "rakhospital.com")[0] == "High"
    assert source_confidence("https://gulfnews.com/a", "rakhospital.com")[0] == "Medium"
    assert source_confidence("https://www.reddit.com/r/dubai/x", "rakhospital.com")[0] == "Low"
    assert source_confidence("https://www.quora.com/q", "rakhospital.com")[0] == "Low"
    assert source_confidence("https://www.zoominfo.com/c/x", "rakhospital.com")[0] == "Low"
    assert source_confidence("https://someblog.net/x", "rakhospital.com")[0] == "Low"
    assert source_confidence("phone call", None, origin="user")[0] == "User"
    assert source_confidence("https://rakhospital.com/x", "rakhospital.com", "group_level")[0] == "Medium"


def test_beds_rule():
    docs = [{"url": "https://rakhospital.com/about", "text": "RAK Hospital is a 104-bed multi-specialty hospital."}]
    f = beds_from("RAK Hospital", docs, "rakhospital.com")
    assert f and f["value"] == "104" and "104-bed" in f["quote"]
    assert beds_from("RAK Hospital", [{"url": "https://rakhospital.com", "text": "We care for you."}], "rakhospital.com") is None


def test_region_and_budget():
    assert region_from_city("Al Qusaidat, Ras Al Khaimah") == "Ras Al Khaimah"
    assert region_from_city("Al Ain") == "Abu Dhabi"
    assert region_from_city("Karachi") is None
    assert estimate_budget(100_000_000) == 3_500_000


def test_api_fields_and_confidence(client):
    auth_headers = register(client)
    r = client.post("/api/v1/leads", headers=auth_headers, json={"name": "Test Hospital", "website": "testhosp.ae",
                    "city": "Dubai", "beds": 200, "budget_usd": 900000, "region": "Dubai"})
    assert r.status_code == 201, r.text
    lead = r.json()
    assert lead["beds"] == 200 and lead["region"] == "Dubai" and lead["budget_usd"] == 900000
    r = client.post(f"/api/v1/leads/{lead['id']}/facts", headers=auth_headers,
                    json={"field": "beds", "value": "220", "source_url": "phone call"})
    assert r.json()["confidence"] == "User"
    facts = client.get(f"/api/v1/leads/{lead['id']}/facts", headers=auth_headers).json()
    assert facts and all("confidence" in f for f in facts)
