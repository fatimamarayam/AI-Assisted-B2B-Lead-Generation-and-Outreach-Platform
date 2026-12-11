"""Outreach workflow with human-in-the-loop (M07, SDD 3.3).

START -> analyse_needs -> write_draft -> fact_check -> human_review [interrupt] -> apply_decision
apply_decision: approve -> END | reject -> END | regenerate -> write_draft | edit -> fact_check

No path reaches Approved without passing human_review (SRS C-04). The graph never sends email.
External LLM calls are injected through OutreachTools so tests run without an LLM.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Callable, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.agents.outreach.checker import (MIN_BODY_WORDS, check_claims, check_length, check_proof_claims,
                                         check_multi_site, check_sender_claims, check_style,
                                         ensure_greeting_and_signature)

WRITE_RETRIES = 2
NEEDS_RETRIES = 1
from app.agents.outreach.schema import Draft, Need


@dataclass
class OutreachTools:
    analyse: Callable[[dict, dict], list[Need]]  # (lead, seller) -> needs
    write: Callable[[dict, list[dict], dict, str, str], Draft]  # (lead, needs, seller, tone, instruction)


class DraftState(TypedDict, total=False):
    lead: dict  # {name, facts: [{id, field, value, quote, source_url}]}
    seller: dict
    tone: str
    instruction: str
    needs: list[dict]
    subject: str
    body: str
    facts_used: list[str]
    unsupported: list[str]
    status: str
    version: int
    decision: dict | None  # {action: approve|reject|regenerate|edit, ...}
    reject_reason: str


_STOP = {"the", "and", "for", "with", "that", "this", "from", "your", "our", "are", "has", "have", "its", "into", "new"}


def fact_appears(fact: dict, text: str) -> bool:
    """Deterministic backup for facts_used: the fact counts as used if most of its key words are in the email."""
    words = [w for w in re.findall(r"[a-z0-9]+", fact["value"].lower()) if len(w) > 2 and w not in _STOP]
    if not words:
        return False
    t = text.lower()
    return sum(1 for w in words if w in t) / len(words) >= 0.6


def _seller_texts(seller: dict) -> list[str]:
    parts = [seller.get("value_proposition", ""), seller.get("company_name", "")]
    parts += seller.get("services", []) + seller.get("differentiators", [])
    parts += [f"{p.get('title', '')} {p.get('result', '')}" for p in seller.get("proof_points", [])]
    return parts


# Facts that say something specific about the prospect, best hook first. City and country are true but they
# do not make an email personal (lab PC test, Dec 10: the only "evidence" for a need was the city).
HOOK_ORDER = ["trigger_event", "need_signal", "tech_signal", "key_services", "description", "locations_count",
              "sub_industry", "ownership", "founded_year", "industry"]
# A raw staff count is a weak, awkward opener ("you serve 1128 employees", lab run on 5.4).
WEAK_EVIDENCE = {"city", "country", "generic_contact", "decision_maker", "revenue_usd", "industry", "sub_industry", "employees"}
_FACT_LABEL = re.compile(r"^\W*(fact\s*)?F?\d+\W*$", re.I)


def real_need(text: str) -> bool:
    """A need is a sentence, not a fact label such as "F3" (lab PC run, Dec 10)."""
    t = (text or "").strip()
    return not _FACT_LABEL.match(t) and len(re.findall(r"[A-Za-z]{2,}", t)) >= 2


def best_hook(facts: list[dict], needs: list[dict]) -> dict | None:
    """The fact the email should mention: the evidence of the first need when it is specific, else the best hook."""
    by_id = {f["id"]: f for f in facts}
    for n in needs:
        f = by_id.get(n.get("evidence_fact_id"))
        if f and f["field"] not in WEAK_EVIDENCE:
            return f
    ranked = [f for f in facts if f["field"] in HOOK_ORDER]
    ranked.sort(key=lambda f: HOOK_ORDER.index(f["field"]))
    return ranked[0] if ranked else None


def uses_specific_fact(facts: list[dict], text: str) -> bool:
    return any(f["field"] not in WEAK_EVIDENCE and fact_appears(f, text) for f in facts)


def greeting_for(lead: dict) -> str:
    names = [f["value"] for f in lead.get("facts", []) if f["field"] == "decision_maker"]
    return f"Dear {names[0].split(' - ')[0].strip()}," if names else f"Dear {lead.get('name', '')} team,"


def signature_for(seller: dict) -> str:
    if (seller.get("signature") or "").strip():
        return "Best regards,\n" + seller["signature"].strip()
    name = seller.get("sender_name") or ""
    return "Best regards,\n" + ", ".join(x for x in (name, seller.get("company_name", "")) if x)


def build_graph(tools: OutreachTools, checkpointer=None):
    def route_start(s: DraftState) -> str:
        return "apply_decision" if s.get("decision") else "analyse_needs"

    def analyse_needs(s: DraftState) -> DraftState:
        fact_ids = {f["id"] for f in s["lead"].get("facts", [])}
        kept: list[dict] = []
        for _ in range(1 + NEEDS_RETRIES):  # small models sometimes return no need or a wrong id (run #5)
            kept = [n.model_dump() for n in tools.analyse(s["lead"], s["seller"])
                    if n.evidence_fact_id in fact_ids and real_need(n.need)
                    and not check_multi_site(n.need, s["lead"].get("facts", []))]  # no invented multi-site needs
            if kept or not fact_ids:
                break
        field_of = {f["id"]: f["field"] for f in s["lead"].get("facts", [])}
        kept.sort(key=lambda n: field_of.get(n["evidence_fact_id"]) in WEAK_EVIDENCE)  # specific evidence first
        return {"needs": kept[:2]}

    def write_draft(s: DraftState) -> DraftState:
        instruction = s.get("instruction", "")
        d = tools.write(s["lead"], s.get("needs", []), s["seller"], s.get("tone", "consultative"), instruction)
        for _ in range(WRITE_RETRIES):  # small local models sometimes return only the greeting (D-16)
            if len(re.findall(r"\w+", d.body)) < MIN_BODY_WORDS:
                fix = ("Your last answer had an empty body. The body MUST be 60 to 120 words: greeting, "
                       "one sentence on a researched fact, how the seller's service helps, and a call to action.")
            else:
                style = check_style(d.subject, d.body, s["lead"].get("name", ""))  # D-18
                style += check_proof_claims(d.body, s["seller"].get("proof_points", []))
                facts_txt = [f"{f['value']} {f.get('quote', '')}" for f in s["lead"].get("facts", [])]
                style += [p + " Their facts describe THEM: never say we provide what they provide."
                          for p in check_sender_claims(d.body, facts_txt, _seller_texts(s["seller"]), s["seller"].get("company_name", ""))]
                hook = best_hook(s["lead"].get("facts", []), s.get("needs", []))
                style += check_multi_site(d.body, s["lead"].get("facts", []))
                staff = [f["value"] for f in s["lead"].get("facts", []) if f["field"] == "employees" and str(f["value"]).isdigit()]
                if any(re.search(r"\b" + n[:-3] + r",?" + n[-3:] + r"\b" if len(n) > 3 else r"\b" + n + r"\b", d.body) for n in staff):
                    style.append("Do not quote the employee count; say 'a team of your size' if size matters.")
                if hook and not uses_specific_fact(s["lead"].get("facts", []), d.subject + " " + d.body):
                    style.append(f"The email is generic. Mention this researched fact in one sentence: "
                                 f"\"{hook['value']}\".")
                if not style:
                    break
                fix = "Fix these problems in your last answer: " + " ".join(style)
            d = tools.write(s["lead"], s.get("needs", []), s["seller"], s.get("tone", "consultative"),
                            (instruction + "\n" if instruction else "") + fix)
        d.body = ensure_greeting_and_signature(d.body, greeting_for(s["lead"]), signature_for(s["seller"]))
        facts = s["lead"].get("facts", [])
        fact_ids = {f["id"] for f in facts}
        used = [i for i in d.facts_used if i in fact_ids]
        used += [f["id"] for f in facts if f["id"] not in used and fact_appears(f, d.subject + " " + d.body)]
        return {"subject": d.subject.strip(), "body": d.body.strip(), "facts_used": used,
                "version": s.get("version", 0) + 1, "decision": None, "instruction": ""}

    def fact_check(s: DraftState) -> DraftState:
        facts = [f"{f['value']} {f.get('quote', '')}" for f in s["lead"].get("facts", [])]
        problems = check_length(s["body"], s["seller"].get("max_words", 150))
        problems += check_claims(s["subject"], s["body"], facts + [s["lead"].get("name", "")], _seller_texts(s["seller"]))
        problems += check_sender_claims(s["body"], facts, _seller_texts(s["seller"]), s["seller"].get("company_name", ""))
        problems += check_style(s["subject"], s["body"], s["lead"].get("name", ""), subject_too=False)
        problems += check_proof_claims(s["body"], s["seller"].get("proof_points", []))
        return {"unsupported": problems, "status": "NeedsFix" if problems else "ReadyForReview", "decision": None}

    def human_review(s: DraftState) -> DraftState:
        decision = interrupt({"status": s["status"], "version": s.get("version")})
        return {"decision": decision}

    def apply_decision(s: DraftState) -> Command:
        d = s["decision"] or {}
        action = d.get("action")
        if action == "approve":
            if s.get("status") != "ReadyForReview":
                raise ValueError("Only a draft that passed the fact check can be approved.")
            return Command(update={"status": "Approved", "decision": None}, goto=END)
        if action == "reject":
            return Command(update={"status": "Rejected", "reject_reason": d.get("reason", ""), "decision": None}, goto=END)
        if action == "regenerate":
            return Command(update={"tone": d.get("tone") or s.get("tone", "consultative"),
                                   "instruction": d.get("instruction", "")}, goto="write_draft")
        if action == "edit":
            return Command(update={"subject": d["subject"], "body": d["body"], "version": s.get("version", 0) + 1},
                           goto="fact_check")
        raise ValueError(f"Unknown action: {action}")

    g = StateGraph(DraftState)
    g.add_node("analyse_needs", analyse_needs)
    g.add_node("write_draft", write_draft)
    g.add_node("fact_check", fact_check)
    g.add_node("human_review", human_review)
    g.add_node("apply_decision", apply_decision, destinations=("write_draft", "fact_check", END))
    g.add_conditional_edges(START, route_start, ["analyse_needs", "apply_decision"])
    g.add_edge("analyse_needs", "write_draft")
    g.add_edge("write_draft", "fact_check")
    g.add_edge("fact_check", "human_review")
    g.add_edge("human_review", "apply_decision")
    return g.compile(checkpointer=checkpointer or InMemorySaver())


def default_tools() -> OutreachTools:
    from app.agents.outreach.prompts import NEEDS_V1, WRITE_V1
    from app.agents.outreach.schema import Needs
    from app.gateway.llm import chat_model

    # Small models copy short ids (F1, F2) reliably but mangle UUIDs, so prompts use short ids.
    def short_ids(lead: dict) -> dict[str, str]:
        return {f"F{i + 1}": f["id"] for i, f in enumerate(lead.get("facts", []))}

    def fmt_facts(lead: dict) -> str:
        return "\n".join(f"[F{i + 1}] {f['field']}: {f['value']}" for i, f in enumerate(lead.get("facts", [])))

    def analyse(lead: dict, seller: dict) -> list[Need]:
        prompt = NEEDS_V1.format(seller=seller.get("company_name", ""), services=", ".join(seller.get("services", [])),
                                 company=lead["name"], facts=fmt_facts(lead))
        r = chat_model("extract").with_structured_output(Needs).invoke(prompt)
        ids = short_ids(lead)
        needs = r.needs if r else []
        for n in needs:
            m = re.search(r"F\d+", n.evidence_fact_id or "")
            n.evidence_fact_id = ids.get(m.group(0) if m else n.evidence_fact_id.strip("[] "), n.evidence_fact_id)
        return needs

    def write(lead: dict, needs: list[dict], seller: dict, tone: str, instruction: str) -> Draft:
        names = [f["value"] for f in lead.get("facts", []) if f["field"] == "decision_maker"]
        greeting = (f"Address the email to {names[0].split(' - ')[0]}." if names
                    else f"No contact name is known: start with \"Dear {lead['name']} team,\". Do not invent a name.")
        proof = "; ".join(f"{p['title']}: {p.get('result', '')}" for p in seller.get("proof_points", [])[:2]) or "none"
        prompt = WRITE_V1.format(
            sender=seller.get("sender_name") or "the sales team", seller=seller.get("company_name", ""),
            company=lead["name"], tone=tone, max_words=seller.get("max_words", 150), facts=fmt_facts(lead),
            needs="\n".join(f"- {n['need']} (service: {n['matching_service']})" for n in needs) or "- general fit",
            value_prop=seller.get("value_proposition", ""), proof=proof,
            services=", ".join(seller.get("services", [])) or "see value proposition",
            instruction=(greeting + "\n" + (f"Extra instruction from the user: {instruction}" if instruction else "")))
        d = chat_model("write").with_structured_output(Draft).invoke(prompt)
        ids = short_ids(lead)
        d.facts_used = [ids.get(x.strip("[] "), x) for x in d.facts_used]
        return d

    return OutreachTools(analyse=analyse, write=write)
