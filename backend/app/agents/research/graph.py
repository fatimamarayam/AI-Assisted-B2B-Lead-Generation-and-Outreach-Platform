"""Company Research agent (M05, SDD 3.2).

A LangGraph workflow: plan -> find_website -> read_website -> search_web -> extract -> verify.
Each step is small so it works with a local 3B-7B model. The `verify` step drops any fact whose
quote is not found in the fetched text, so the agent cannot invent facts (FR-M05-04).

External calls are injected through `ResearchTools`, so tests run without internet or an LLM.
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Callable, TypedDict
from urllib.parse import urljoin

from langgraph.graph import END, START, StateGraph

from app.agents.research.prompts import EXTRACT_V1, PROMPT_VERSION
from app.agents.research.schema import ExtractedFact, Extraction

MAX_FETCHES = 12  # SDD 3.2 limits
MAX_SEARCHES = 6
BUDGET_S = 90
SITE_PAGES = ["", "about", "about-us", "who-we-are", "services", "contact", "contact-us", "careers", "news"]
MAX_CHARS_PER_SOURCE = 2500
MAX_TOTAL_CHARS = 20000  # about 5k tokens, fits the 8k context with the prompt and answer


@dataclass
class ResearchTools:
    search: Callable[[str], list[dict]]
    news: Callable[[str], list[dict]]
    fetch: Callable[[str], str | None]
    extract: Callable[[str, list[dict]], list[ExtractedFact]]


class ResearchState(TypedDict, total=False):
    company: str
    domain: str | None
    started: float
    queries: list[str]
    docs: list[dict]  # {url, text}
    facts: list[dict]
    dropped: int
    log: list[str]
    fetches: int
    searches: int


def _over_budget(s: ResearchState) -> bool:
    return time.monotonic() - s["started"] > BUDGET_S


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip().lower()


def build_graph(tools: ResearchTools):
    def plan(s: ResearchState) -> ResearchState:
        c = s["company"]
        return {"queries": [f"{c} CEO", f"{c} number of employees", f"{c} expansion new hospital 2026",
                            f"{c} revenue"], "docs": [], "log": [], "fetches": 0, "searches": 0}

    def find_website(s: ResearchState) -> ResearchState:
        if s.get("domain"):
            return {"log": s["log"] + [f"website given: {s['domain']}"]}
        hits = tools.search(f"{s['company']} official website")
        domain = None
        for h in hits:
            m = re.match(r"https?://(?:www\.)?([^/]+)", h["url"])
            if m:
                domain = m.group(1).lower()
                break
        return {"domain": domain, "searches": s["searches"] + 1,
                "log": s["log"] + [f"website found: {domain}" if domain else "website not found"]}

    def read_website(s: ResearchState) -> ResearchState:
        if not s.get("domain"):
            return {}
        docs, fetches, log = list(s["docs"]), s["fetches"], list(s["log"])
        base = f"https://{s['domain']}/"
        for page in SITE_PAGES:
            if fetches >= MAX_FETCHES or _over_budget(s):
                break
            url = urljoin(base, page)
            fetches += 1
            try:
                text = tools.fetch(url)
            except Exception as e:  # blocked or failed page: skip and log (alt flow 4a)
                log.append(f"skip {url}: {e}")
                continue
            if text and all(d["text"] != text for d in docs):
                docs.append({"url": url, "text": text[:MAX_CHARS_PER_SOURCE]})
        return {"docs": docs, "fetches": fetches, "log": log + [f"read {len(docs)} site pages"]}

    def search_web(s: ResearchState) -> ResearchState:
        docs, searches = list(s["docs"]), s["searches"]
        for q in s["queries"]:
            if searches >= MAX_SEARCHES or _over_budget(s):
                break
            searches += 1
            for h in tools.search(q)[:3]:
                if h.get("snippet"):
                    docs.append({"url": h["url"], "text": f"{h['title']}. {h['snippet']}"})
        if searches < MAX_SEARCHES and not _over_budget(s):
            searches += 1
            for h in tools.news(s["company"])[:3]:
                docs.append({"url": h["url"], "text": f"{h.get('date', '')} {h['title']}. {h.get('snippet', '')}"})
        return {"docs": docs, "searches": searches, "log": s["log"] + [f"{len(docs)} sources collected"]}

    def extract(s: ResearchState) -> ResearchState:
        if not s["docs"]:
            return {"facts": [], "log": s["log"] + ["no sources, nothing extracted"]}
        docs, total = [], 0
        for d in s["docs"]:  # keep within the model's context window
            if total + len(d["text"]) > MAX_TOTAL_CHARS:
                break
            docs.append(d)
            total += len(d["text"])
        facts = tools.extract(s["company"], docs)
        return {"facts": [f.model_dump() for f in facts], "log": s["log"] + [f"{len(facts)} facts proposed"]}

    def verify(s: ResearchState) -> ResearchState:
        by_url = {d["url"]: _norm(d["text"]) for d in s["docs"]}
        kept, dropped = [], 0
        for f in s.get("facts", []):
            text = by_url.get(f["source_url"])
            if text and len(f["quote"]) >= 8 and _norm(f["quote"]) in text:
                kept.append(f)
            else:
                dropped += 1
        return {"facts": kept, "dropped": dropped,
                "log": s["log"] + [f"{len(kept)} facts verified, {dropped} dropped (quote not in source)"]}

    g = StateGraph(ResearchState)
    for name, fn in [("plan", plan), ("find_website", find_website), ("read_website", read_website),
                     ("search_web", search_web), ("extract", extract), ("verify", verify)]:
        g.add_node(name, fn)
    g.add_edge(START, "plan")
    g.add_edge("plan", "find_website")
    g.add_edge("find_website", "read_website")
    g.add_edge("read_website", "search_web")
    g.add_edge("search_web", "extract")
    g.add_edge("extract", "verify")
    g.add_edge("verify", END)
    return g.compile()


def run_research(company: str, domain: str | None, tools: ResearchTools) -> dict:
    graph = build_graph(tools)
    return graph.invoke({"company": company, "domain": domain, "started": time.monotonic()})


# ---------- default tools: real web + local LLM ----------

def default_tools() -> ResearchTools:
    from app.gateway import search, web
    from app.gateway.llm import chat_model

    def llm_extract(company: str, docs: list[dict]) -> list[ExtractedFact]:
        sources = "\n\n".join(f"[SOURCE {i + 1}] URL: {d['url']}\n{d['text']}" for i, d in enumerate(docs))
        model = chat_model("extract").with_structured_output(Extraction)
        result = model.invoke(EXTRACT_V1.format(company=company, sources=sources))
        return result.facts if result else []

    return ResearchTools(search=search.web_search, news=search.news_search, fetch=web.fetch_text, extract=llm_extract)


__all__ = ["ResearchTools", "run_research", "default_tools", "PROMPT_VERSION"]
