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
    assert ownership_type("Dr Ahmed Al Mansoori") is None             # a person or plain name: unknown, not a mismatch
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


# --- Sprint 4.6: fixes from real test run #5 ---------------------------------------------------------

def test_d17_company_group_parent_means_private():
    from app.modules.scoring.service import ownership_type
    assert ownership_type("Arabian Healthcare Group") == "Private"
    assert ownership_type("Mubadala Investments") == "Private"
    assert ownership_type("Ministry of Health") == "Government"
    assert ownership_type("Dr Ahmed") is None


def test_d18_dangling_opener_and_generic_subject():
    from app.agents.outreach.checker import check_style
    body = ("Dear RAK Hospital team,\n\nI hope you are well. As a leading tertiary care facility in Ras Al Khaimah, "
            "I understand the role your hospital plays.")
    assert check_style("Patient portal idea for RAK Hospital", body, "RAK Hospital", subject_too=False)
    good = body.replace("I understand the role your hospital plays", "RAK Hospital plays a key role")
    assert check_style("Patient portal idea for RAK Hospital", good, "RAK Hospital") == []
    assert check_style("Enhance Your Healthcare Operations with Advanced Solutions", good, "RAK Hospital")
    assert check_style("Enhance Your Healthcare Operations with Advanced Solutions", good, "RAK Hospital",
                       subject_too=False) == []


def test_d19_new_research_replaces_values_from_old_agent_facts():
    from types import SimpleNamespace
    from app.modules.leads.models import Company
    from app.modules.research.service import apply_facts_to_company, clear_agent_values
    c = Company(name="RAK Hospital", industry="Hospitals, Respiratory Medicine", city="Dubai", tech_signals=[])
    old = [SimpleNamespace(field="industry", value="Hospitals, Respiratory Medicine", origin="agent")]
    clear_agent_values(c, old)
    assert c.industry is None and c.city == "Dubai"  # user value kept
    apply_facts_to_company(c, [SimpleNamespace(field="industry", value="Hospitals and Health Care", origin="agent")])
    assert c.industry == "Hospitals and Health Care"


def test_needs_retry_and_loose_fact_id():
    from app.agents.outreach.graph import build_graph, OutreachTools
    from app.agents.outreach.schema import Draft, Need
    calls = {"n": 0}

    def analyse(lead, seller):
        calls["n"] += 1
        return [] if calls["n"] == 1 else [Need(need="Long patient waits", evidence_fact_id="f1", matching_service="Patient portals")]

    def write(lead, needs, seller, tone, instruction):
        assert needs, "needs should reach the writer"
        return Draft(subject="Patient portal idea for RAK Hospital",
                     body="Dear RAK Hospital team, " + "RAK Hospital serves many patients in Ras Al Khaimah. " * 6,
                     facts_used=["f1"])

    g = build_graph(OutreachTools(analyse=analyse, write=write))
    lead = {"name": "RAK Hospital", "facts": [{"id": "f1", "field": "city", "value": "Ras Al Khaimah", "quote": ""}]}
    out = g.invoke({"lead": lead, "seller": {"company_name": "NexaSoft", "services": ["Patient portals"]}},
                   {"configurable": {"thread_id": "t46"}})
    assert calls["n"] == 2 and out["needs"]


# --- Sprint 4.7: fixes from real test run #6 ---------------------------------------------------------

def test_d20_year_is_not_part_of_employee_count():
    from app.modules.leads.importer import to_int
    assert to_int("791 (as of June 2026)") == 791
    assert to_int("791 as of 2026") == 791
    assert to_int("200-500") == 350
    assert to_int("200 to 500 employees") == 350
    assert to_int("8,000+") == 8000
    assert to_int("$90M") == 90_000_000
    assert to_int("1.2 billion") == 1_200_000_000
    assert to_int("500 team members") == 500


def test_d21_greeting_and_profile_signature_added():
    from app.agents.outreach.checker import ensure_greeting_and_signature
    body = "As a tertiary care hospital, RAK Hospital serves many patients.\n\nBest regards,\nSara"
    out = ensure_greeting_and_signature(body, "Dear RAK Hospital team,", "Best regards,\nSara Malik, NexaSoft Solutions")
    assert out.startswith("Dear RAK Hospital team,")
    assert out.endswith("Sara Malik, NexaSoft Solutions") and out.count("Best regards") == 1


def test_d24_city_part_matches_icp_city():
    from app.modules.scoring.engine import Attribute, match
    a = Attribute(field="location", kind="location", weight=1, values=["Ras Al Khaimah"], countries=["United Arab Emirates"])
    assert match(a, {"city": "Al Qusaidat, Ras Al Khaimah", "country": "United Arab Emirates"}) == 1.0


def test_d23_old_trigger_event_dropped():
    from datetime import date
    from app.agents.research.graph import too_old
    assert too_old("Opening of the first Catheterization Laboratory in 2009")
    assert not too_old(f"New oncology wing opened in {date.today().year}")
    assert not too_old("Plans a new wing")  # no year: keep it


# --- Sprint 4.9: fixes from real test run #8 ---------------------------------------------------------

def test_d26_meeting_length_is_not_a_claim():
    from app.agents.outreach.checker import check_claims
    body = "Dear team, ... Would you be open to a 15-minute call next week? Or 30 mins on Monday?"
    assert check_claims("Idea for RAK Hospital", body, [], []) == []
    assert check_claims("x", "You have 500 beds.", [], [])  # other numbers are still checked


def test_d25_agent_filled_columns_are_remembered_and_replaced():
    from types import SimpleNamespace as F
    from app.modules.leads.models import Company
    from app.modules.research.service import apply_facts_to_company, clear_agent_values
    # legacy lead (researched before 4.9): employees 1408 came from the old buggy reader
    c = Company(name="RAK Hospital", employees=1408, city="Dubai", tech_signals=[], agent_fields=None)
    clear_agent_values(c, [F(field="employees", value="791 (as of June 2026)", origin="agent")])
    assert c.employees is None and c.city == "Dubai"
    apply_facts_to_company(c, [F(field="employees", value="791 (as of June 2026)", origin="agent")])
    assert c.employees == 791 and c.agent_fields == ["employees"]
    # next run replaces it; a user fact wins and is never cleared afterwards
    clear_agent_values(c, [])
    assert c.employees is None
    apply_facts_to_company(c, [F(field="employees", value="800", origin="user"),
                               F(field="employees", value="791", origin="agent")])
    assert c.employees == 800 and "employees" not in c.agent_fields
    clear_agent_values(c, [])
    assert c.employees == 800


def test_d27_field_not_found_again_keeps_earlier_value():
    from types import SimpleNamespace as F
    from app.modules.leads.models import Company
    from app.modules.research.service import clear_agent_values
    c = Company(name="RAK Hospital", employees=791, industry="Hospitals", tech_signals=[],
                agent_fields=["employees", "industry"])
    old = [F(field="employees", value="791", origin="agent"), F(field="industry", value="Hospitals", origin="agent")]
    clear_agent_values(c, old, {"industry", "city"})  # run #9 found industry again but no employee count
    assert c.employees == 791 and c.industry is None
    assert c.agent_fields == ["employees"]


# --- Sprint 4.11: fixes from agent evaluation #1 ------------------------------------------------------

def test_e1_same_name_company_in_another_country_is_dropped():
    from app.agents.research.graph import ResearchTools, run_research, wrong_place
    hints = [{"field": "country", "values": ["United Arab Emirates", "UAE"]}, {"field": "city", "values": ["Dubai"]}]
    targets = ["united arab emirates", "uae", "dubai"]
    assert wrong_place("Prime Healthcare operates 51 hospitals in 14 states across the United States.", targets)
    assert not wrong_place("Prime Healthcare Group runs medical centres in Dubai.", targets)
    assert not wrong_place("Prime Healthcare Group expands.", targets)  # no place named: keep
    queries = []

    def search(q):
        queries.append(q)
        return [{"url": "https://us.example/prime", "title": "Prime Healthcare Group",
                 "snippet": "Prime Healthcare Group is based in California, United States."},
                {"url": "https://ae.example/prime", "title": "Prime Healthcare Group",
                 "snippet": "Prime Healthcare Group operates hospitals in Dubai, UAE."}]
    tools = ResearchTools(search=search, news=lambda q: [], fetch=lambda u: None, extract=lambda c, d: [])
    r = run_research("Prime Healthcare Group", None, tools, hints)
    assert all("us.example" not in d["url"] for d in r["docs"])
    assert any("ae.example" in d["url"] for d in r["docs"])
    assert "United Arab Emirates" in queries[0]


def test_e1_doctor_counts_are_not_employees_and_lists_are_cleaned():
    from app.agents.research.graph import clean_value, plausible_employees
    assert not plausible_employees("1,732 Doctors", "Our network has 1,732 doctors.")
    assert not plausible_employees("Over 150 expert doctors", "Over 150 expert doctors")
    assert not plausible_employees("114 beds", "a 114-bed hospital")
    assert plausible_employees("791", "RAK Hospital has 791 employees.")
    assert plausible_employees("8,000+ staff", "more than 8,000 staff")
    assert clean_value("employees", "[2,047, 2,119, 2,132]") == "2,047"


def test_e1_name_named_by_two_websites_is_accepted():
    from app.agents.research.graph import corroborated
    docs = [{"url": "https://a.example/x", "text": "Dr. Raza Siddiqui is the CEO of RAK Hospital."},
            {"url": "https://b.example/y", "text": "RAK Hospital executive director Raza Siddiqui said..."}]
    assert corroborated("Dr. Raza Siddiqui - CEO", docs)
    assert not corroborated("Dr. Raza Siddiqui - CEO", docs[:1])
    assert not corroborated("Raza", docs)


def test_e1_evaluator_health_care_spelling_and_plurals():
    from evaluation.evaluate import match
    assert match("industry", "Healthcare - Hospital + clinic group", "Hospitals and Health Care")


def test_e2_one_employee_number_and_top_person_only():
    from app.agents.research.graph import employee_number, plausible_employees, top_decision_maker
    assert employee_number("in the range of 2,047 to 2,132") == "2089"
    assert not plausible_employees("28", "Thumbay Clinics has 28 locations")
    assert plausible_employees("7,519 employees", "Mediclinic employs 7,519 people")
    assert top_decision_maker("Jamil Ahmed - CEO")
    assert top_decision_maker("David Hadley - Chief Executive Officer")
    assert not top_decision_maker("Ali Khan - SVP; Sara Noor - HR Chief; Omar Ali - Director")
    assert not top_decision_maker("Sara Noor - Chief Human Resources Officer")


# --- Sprint 4.13: fixes from the first lab PC run (qwen2.5:3b, Dec 10) -----------------------------------

def test_l1_mojibake_text_is_repaired():
    from app.gateway.web import repair_text
    assert repair_text("the groupâ\u0080\u0099s hospitals") == "the group’s hospitals"
    assert repair_text("groupâ€™s café") == "group’s café"
    assert repair_text("Café — normal text") == "Café — normal text"


def test_l2_place_fact_needs_a_quote_that_names_the_place():
    from app.agents.research.graph import ResearchTools, run_research
    from app.agents.research.schema import ExtractedFact
    page = ("RAK Hospital is part of Arabian Healthcare Group. It is a private hospital. "
            "The hospital is located in Ras Al Khaimah, United Arab Emirates.")
    weak = "RAK Hospital is part of Arabian Healthcare Group."
    hints = [{"field": "country", "values": ["United Arab Emirates", "UAE"],
              "canonical": {"United Arab Emirates": "United Arab Emirates", "UAE": "United Arab Emirates"}},
             {"field": "city", "values": ["Ras Al Khaimah", "Dubai"]}]

    def extract(company, docs):
        u = docs[0]["url"]
        return [ExtractedFact(field="country", value="UAE", quote=weak, source_url=u),
                ExtractedFact(field="city", value="Dubai", quote=weak, source_url=u)]
    tools = ResearchTools(search=lambda q: [], news=lambda q: [], fetch=lambda u: page, extract=extract)
    r = run_research("RAK Hospital", "rakhospital.com", tools, hints)
    facts = {f["field"]: f for f in r["facts"]}
    assert "United Arab Emirates" in facts["country"]["quote"]      # weak quote replaced by the real sentence
    assert facts["city"]["value"] != "Dubai"                         # Dubai is never named: LLM value dropped
    assert "Ras Al Khaimah" in facts["city"]["quote"]                 # rule step finds the real city instead


def test_l3_generic_email_is_retried_with_a_specific_fact():
    from app.agents.outreach.graph import OutreachTools, build_graph
    from app.agents.outreach.schema import Draft, Need
    seen = []

    def analyse(lead, seller):
        return [Need(need="Custom software", evidence_fact_id="f1", matching_service="Patient portals"),
                Need(need="Patient access", evidence_fact_id="f2", matching_service="Patient portals")]

    def write(lead, needs, seller, tone, instruction):
        seen.append(instruction)
        extra = "Its new 50-bed cardiac centre opened this year. " if "cardiac" in instruction else ""
        return Draft(subject="Patient portal idea for RAK Hospital",
                     body="Dear RAK Hospital team, " + extra + "Hospitals often may benefit from patient portals. " * 5
                          + "Would you be open to a 15-minute call next week?", facts_used=[])

    lead = {"name": "RAK Hospital", "facts": [
        {"id": "f1", "field": "city", "value": "Ras Al Khaimah", "quote": ""},
        {"id": "f2", "field": "trigger_event", "value": "new 50-bed cardiac centre opened", "quote": ""}]}
    out = build_graph(OutreachTools(analyse=analyse, write=write)).invoke(
        {"lead": lead, "seller": {"company_name": "NexaSoft", "services": ["Patient portals"]}},
        {"configurable": {"thread_id": "t413"}})
    assert out["needs"][0]["evidence_fact_id"] == "f2"               # specific evidence first, not the city
    assert any("cardiac" in i for i in seen)                          # retry asked for the specific fact
    assert "f2" in out["facts_used"]


# --- Sprint 4.14: fixes from lab PC run on 4.13 -----------------------------------------------------------

def test_l4_made_up_track_record_is_flagged_without_proof_points():
    from app.agents.outreach.checker import check_proof_claims
    bad = "We have successfully helped other hospitals in the region to connect their systems."
    assert check_proof_claims(bad, [])
    assert check_proof_claims("Our clients see faster billing.", [])
    assert check_proof_claims(bad, [{"title": "Patient portal for City Clinic", "result": "30% fewer calls"}]) == []
    assert check_proof_claims("NexaSoft builds patient portals. Would you be open to a call?", []) == []


def test_l5_fact_label_is_not_a_need():
    from app.agents.outreach.graph import real_need
    assert not real_need("F3")
    assert not real_need("[F3]")
    assert not real_need("Fact 2")
    assert real_need("Connect patient data across the group's hospitals")


# --- Sprint 4.15: size and technology signals were never found, so every lead stayed Cold -------------------

def test_l6_site_sentences_give_staff_count_and_tech_signal():
    from app.agents.research.graph import employees_from, tech_signals_from
    docs = [{"url": "https://rakhospital.com/about", "text": "RAK Hospital has 300 doctors and 450 beds. "
             "Our team of over 1,200 staff serves patients. We launched telemedicine services across the UAE."},
            {"url": "https://other.example/x", "text": "Some clinic offers a mobile app for bookings."}]
    staff = employees_from("RAK Hospital", docs, "rakhospital.com")
    assert staff["value"] == "1200" and "1,200 staff" in staff["quote"]
    sig = tech_signals_from(docs, "rakhospital.com")
    assert len(sig) == 1 and "telemedicine" in sig[0]["value"]           # only the company's own site
    assert employees_from("RAK Hospital", [docs[0] | {"text": "We have 300 doctors."}], "rakhospital.com") is None


def test_l7_free_text_signals_match_icp_labels():
    from app.modules.scoring.engine import match, signal_matches
    assert signal_matches("We launched telemedicine services", "Digital transformation")
    assert signal_matches("New 150-bed wing opened in 2026", "New facility")
    assert signal_matches("Hiring software developers for the HIS team", "Hiring IT")
    assert not signal_matches("Hiring nurses", "Hiring IT")
    attr = _attr("tech_signals")
    assert match(attr, ["We launched telemedicine services", "New wing opened"]) == 0.5


def test_l8_temperature_is_not_a_staff_count():
    from app.agents.research.graph import employees_from, plausible_employees
    hot = "In summer temperatures above 40 degrees, people should drink water and our staff can help."
    assert not plausible_employees("40", hot)
    assert employees_from("RAK Hospital", [{"url": "https://rakhospital.com/news", "text": "RAK Hospital news. " + hot}],
                          "rakhospital.com") is None
    assert plausible_employees("1,200 staff", "Our team of over 1,200 staff serves patients.")
    assert plausible_employees("7519", "The group has 7,519 employees across the UAE.")


def test_hospitals_like_yours_is_not_a_seller_claim():
    # Found in the lab demo: "helping hospitals like yours" was flagged as the seller claiming 'yours'.
    body = ("Lab Demo Software House specializes in custom software development and healthcare data integration, "
            "helping hospitals like yours connect their systems.")
    facts = ["Medcare is a hospital group. Find the one nearest yours."]
    seller = ["Custom software development", "Healthcare data integration"]
    assert check_sender_claims(body, facts, seller, "Lab Demo Software House") == []
