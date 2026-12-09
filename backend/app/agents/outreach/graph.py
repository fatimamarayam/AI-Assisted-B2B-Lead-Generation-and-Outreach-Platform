"""Outreach workflow with human-in-the-loop (M07, SDD 3.3).

START -> analyse_needs -> write_draft -> fact_check -> human_review [interrupt] -> apply_decision
apply_decision: approve -> END | reject -> END | regenerate -> write_draft | edit -> fact_check

No path reaches Approved without passing human_review (SRS C-04). The graph never sends email.
External LLM calls are injected through OutreachTools so tests run without an LLM.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.agents.outreach.checker import check_claims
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


def _seller_texts(seller: dict) -> list[str]:
    parts = [seller.get("value_proposition", ""), seller.get("company_name", "")]
    parts += seller.get("services", []) + seller.get("differentiators", [])
    parts += [f"{p.get('title', '')} {p.get('result', '')}" for p in seller.get("proof_points", [])]
    return parts


def build_graph(tools: OutreachTools, checkpointer=None):
    def route_start(s: DraftState) -> str:
        return "apply_decision" if s.get("decision") else "analyse_needs"

    def analyse_needs(s: DraftState) -> DraftState:
        needs = tools.analyse(s["lead"], s["seller"])
        fact_ids = {f["id"] for f in s["lead"].get("facts", [])}
        return {"needs": [n.model_dump() for n in needs if n.evidence_fact_id in fact_ids][:2]}

    def write_draft(s: DraftState) -> DraftState:
        d = tools.write(s["lead"], s.get("needs", []), s["seller"], s.get("tone", "consultative"),
                        s.get("instruction", ""))
        fact_ids = {f["id"] for f in s["lead"].get("facts", [])}
        return {"subject": d.subject.strip(), "body": d.body.strip(),
                "facts_used": [i for i in d.facts_used if i in fact_ids],
                "version": s.get("version", 0) + 1, "decision": None, "instruction": ""}

    def fact_check(s: DraftState) -> DraftState:
        facts = [f"{f['value']} {f.get('quote', '')}" for f in s["lead"].get("facts", [])]
        problems = check_claims(s["subject"], s["body"], facts + [s["lead"].get("name", "")], _seller_texts(s["seller"]))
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

    def fmt_facts(lead: dict) -> str:
        return "\n".join(f"[{f['id']}] {f['field']}: {f['value']}" for f in lead.get("facts", []))

    def analyse(lead: dict, seller: dict) -> list[Need]:
        prompt = NEEDS_V1.format(seller=seller.get("company_name", ""), services=", ".join(seller.get("services", [])),
                                 company=lead["name"], facts=fmt_facts(lead))
        r = chat_model("extract").with_structured_output(Needs).invoke(prompt)
        return r.needs if r else []

    def write(lead: dict, needs: list[dict], seller: dict, tone: str, instruction: str) -> Draft:
        proof = "; ".join(f"{p['title']}: {p.get('result', '')}" for p in seller.get("proof_points", [])[:2]) or "none"
        prompt = WRITE_V1.format(
            sender=seller.get("sender_name") or "the sales team", seller=seller.get("company_name", ""),
            company=lead["name"], tone=tone, max_words=seller.get("max_words", 150), facts=fmt_facts(lead),
            needs="\n".join(f"- {n['need']} (service: {n['matching_service']})" for n in needs) or "- general fit",
            value_prop=seller.get("value_proposition", ""), proof=proof,
            instruction=f"Extra instruction from the user: {instruction}" if instruction else "")
        return chat_model("write").with_structured_output(Draft).invoke(prompt)

    return OutreachTools(analyse=analyse, write=write)
