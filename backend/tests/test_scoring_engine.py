"""Unit tests for the scoring engine (FR-M06-01..06)."""
import pytest

from app.modules.scoring.engine import Attribute, Exclusion, match, score_lead, tier_for
from app.modules.scoring.templates import ICP_TEMPLATES

ICP = ICP_TEMPLATES["uae-healthcare"]
ATTRS = [Attribute(**a) for a in ICP["attributes"]]
EXCL = [Exclusion(**e) for e in ICP["exclusions"]]

STRONG = {
    "industry": "Hospital", "location": {"city": "Dubai", "country": "UAE"},
    "employees": 1500, "revenue_usd": 90_000_000, "ownership": "Private",
    "region": "Dubai", "beds": 300, "budget_usd": 3_150_000,
    "tech_signals": ["Legacy HIS", "New facility", "Hiring IT", "Digital transformation"],
}


def test_perfect_lead_scores_100_and_is_hot():
    r = score_lead(STRONG, ATTRS, EXCL)
    assert r.fit_score == 100
    assert r.tier == "Hot"
    assert r.completeness == 1.0
    assert len([x for x in r.reasons if x.direction == "+"]) == 3


def test_deterministic():
    assert score_lead(STRONG, ATTRS, EXCL) == score_lead(STRONG, ATTRS, EXCL)


def test_exclusion_disqualifies():
    r = score_lead({**STRONG, "ownership": "Government"}, ATTRS, EXCL)
    assert r.tier == "Disqualified"
    assert "Government" in r.reasons[0].detail


def test_missing_data_flags_needs_research_and_never_hot():
    sparse = {"industry": "Hospital", "location": {"city": "Dubai", "country": "UAE"}}
    r = score_lead(sparse, ATTRS, EXCL)
    assert r.completeness < 0.5
    assert r.needs_research is True
    assert r.tier != "Hot"
    assert any(x.direction == "-" and "unknown" in x.detail for x in r.reasons)


def test_semantic_weighting():
    r = score_lead(STRONG, ATTRS, EXCL, semantic_score=50)
    assert r.fit_score == pytest.approx(0.6 * 100 + 0.4 * 50)


@pytest.mark.parametrize("score,tier", [(75, "Hot"), (74.99, "Warm"), (50, "Warm"), (49.9, "Cold")])
def test_tier_thresholds(score, tier):
    assert tier_for(score) == tier


def test_match_functions():
    cat = Attribute(field="industry", kind="categorical", weight=1, values=["Hospital"], related=["Clinic"])
    assert match(cat, "hospital") == 1.0
    assert match(cat, "Clinic") == 0.5
    assert match(cat, "Bank") == 0.0
    assert match(cat, None) is None

    rng = Attribute(field="employees", kind="range", weight=1, min=200, max=10000)
    assert match(rng, 500) == 1.0
    assert match(rng, 150) == pytest.approx(0.5)  # 50 below 200, decay span 100
    assert match(rng, 50) == 0.0

    loc = Attribute(field="location", kind="location", weight=1, values=["Dubai"], countries=["UAE"])
    assert match(loc, {"city": "Dubai", "country": "UAE"}) == 1.0
    assert match(loc, {"city": "Fujairah", "country": "UAE"}) == 0.7
    assert match(loc, {"city": "Lahore", "country": "Pakistan"}) == 0.0

    st = Attribute(field="t", kind="set", weight=1, values=["A", "B"])
    assert match(st, ["a"]) == 0.5


def test_zero_weight_attribute_ignored():
    attrs = [Attribute(field="industry", kind="categorical", weight=5, values=["Hospital"]),
             Attribute(field="ownership", kind="categorical", weight=0, values=["Private"])]
    r = score_lead({"industry": "Hospital", "ownership": "Government"}, attrs)
    assert r.fit_score == 100
