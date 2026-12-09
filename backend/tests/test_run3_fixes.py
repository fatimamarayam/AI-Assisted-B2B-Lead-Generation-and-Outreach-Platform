"""Regression tests for defects found in real test ST-01 run #3 (RAK Hospital, Sprint 4.3)."""
from app.agents.outreach.checker import check_sender_claims
from app.agents.research.graph import MAX_SOURCES_TO_LLM, rank_sources
from app.modules.scoring.engine import Attribute, match
from app.modules.scoring.templates import ICP_TEMPLATES

SELLER = ["NexaSoft Solutions", "Hospital information systems", "Patient portals", "Healthcare analytics"]
FACTS = ["Hospitals and Health Care, Hospitals &amp; Clinics, Respiratory Medicine", "Ras Al Khaimah"]


def _attr(field):
    return Attribute(**next(a for a in ICP_TEMPLATES["uae-healthcare"]["attributes"] if a["field"] == field))


def test_d11_combined_industry_label_matches_icp():
    industry = _attr("industry")
    assert match(industry, FACTS[0]) == 1.0          # directory label mentions 'Hospitals'
    assert match(industry, "Dental Clinic") == 0.5    # related value 'Clinic'
    assert match(industry, "Software") == 0.0
    assert match(_attr("ownership"), "Public-private partnership") == 0.5  # exact related wins over 'private'


def test_d12_false_claim_about_seller_is_flagged():
    bad = ("At NexaSoft Solutions, we specialize in software for hospitals and clinics, particularly in "
           "respiratory medicine. Given your focus on care in Ras Al Khaimah, we can help.")
    problems = check_sender_claims(bad, FACTS, SELLER, "NexaSoft Solutions")
    assert len(problems) == 1 and "respiratory" in problems[0]
    good = "NexaSoft builds hospital information systems and patient portals. We focus on helping hospitals."
    assert check_sender_claims(good, FACTS, SELLER, "NexaSoft Solutions") == []


def test_d13_best_sources_first_and_capped():
    docs = [{"url": f"https://blog{i}.example.com/x", "text": "t"} for i in range(20)]
    docs += [{"url": "https://en.wikipedia.org/wiki/RAK_Hospital", "text": "w"},
             {"url": "https://rakhospital.com/about", "text": "o"},
             {"url": "https://rocketreach.co/rak", "text": "d"}]
    ranked = rank_sources(docs, "rakhospital.com")
    assert [d["text"] for d in ranked[:3]] == ["o", "w", "d"]
    assert MAX_SOURCES_TO_LLM == 12


# --- Run #4 (Sprint 4.4) defects ---------------------------------------------------------------------
from app.agents.outreach.graph import OutreachTools  # noqa: E402
from app.agents.outreach.schema import Draft, Need  # noqa: E402
from app.agents.research.graph import EMPTY_VALUE  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.outreach.router import get_outreach_tools  # noqa: E402
from app.modules.research.router import get_tools  # noqa: E402
from app.modules.scoring.service import ownership_type  # noqa: E402
from tests.conftest import register  # noqa: E402
from tests.test_outreach import FILLER, PROFILE, first_draft  # noqa: E402
from tests.test_research import TOOLS as RESEARCH_TOOLS  # noqa: E402


def test_d14_parent_company_name_is_not_an_ownership_type():
    assert ownership_type("Arabian Healthcare Group") is None        # unknown, not a mismatch
    assert ownership_type("Ministry of Health and Prevention") == "Government"
    assert ownership_type("Privately held") == "Privately held"
    assert ownership_type("Public-private partnership") == "Public-private partnership"


def test_d15_empty_values_are_not_facts():
    for v in ["Not specified", "not available.", "N/A", "Unknown", "-", "None"]:
        assert EMPTY_VALUE.match(v), v
    for v in ["Ras Al Khaimah", "2007", "Not-for-profit hospital"]:
        assert not EMPTY_VALUE.match(v), v


class GreetingOnlyLLM:
    def __init__(self):
        self.calls = 0

    def analyse(self, lead, seller):
        f = next(x for x in lead["facts"] if x["field"] == "trigger_event")
        return [Need(need="Systems for the new wing", evidence_fact_id=f["id"], matching_service="Hospital information systems")]

    def write(self, lead, needs, seller, tone, instruction):
        self.calls += 1
        if self.calls == 1:  # what qwen2.5:7b returned in run #4
            return Draft(subject="Hello", body="Dear RAK Hospital team,", facts_used=[])
        assert "empty body" in instruction
        return Draft(subject="Your new wing", body="Congratulations on the 150-bed wing in 2026." + FILLER, facts_used=[])


def test_d16_greeting_only_body_is_retried(client):
    llm = GreetingOnlyLLM()
    try:
        app.dependency_overrides[get_tools] = lambda: RESEARCH_TOOLS
        app.dependency_overrides[get_outreach_tools] = lambda: OutreachTools(analyse=llm.analyse, write=llm.write)
        h = register(client)
        lead = client.post("/api/v1/leads", headers=h, json={"name": "Sample Hospital Dubai"}).json()
        client.post("/api/v1/research", headers=h, json={"lead_ids": [lead["id"]]})
        client.put("/api/v1/profile", headers=h, json=PROFILE)
        d = first_draft(client, h, lead)
        assert llm.calls == 2 and d["status"] == "ReadyForReview", d
    finally:
        app.dependency_overrides.clear()
