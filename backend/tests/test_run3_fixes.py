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
