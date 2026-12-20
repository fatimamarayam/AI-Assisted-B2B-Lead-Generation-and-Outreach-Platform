"""Describe your ideal customer in one sentence and get an ICP draft (like Hunter's AI search box).
Rules first (offline, explainable); the LLM only fills the industry when no known industry word is found.
The result is a suggestion shown in the ICP editor; nothing is saved until the user saves it."""
from __future__ import annotations

import re
from typing import Callable

INDUSTRIES = {
    "hospital": ("Hospital", ["Hospital group", "Multi-specialty clinic group"], ["Clinic", "Healthcare"]),
    "clinic": ("Clinic", ["Multi-specialty clinic group"], ["Hospital", "Healthcare"]),
    "healthcare": ("Healthcare", ["Hospital", "Clinic"], ["Diagnostics", "Pharmacy"]),
    "diagnostic": ("Diagnostics", ["Laboratory"], ["Healthcare"]),
    "pharma": ("Pharmaceuticals", ["Pharmacy"], ["Healthcare"]),
    "saas": ("Software", ["SaaS"], ["IT services"]),
    "software": ("Software", ["SaaS"], ["IT services"]),
    "fintech": ("Fintech", ["Financial services"], ["Banking"]),
    "bank": ("Banking", ["Financial services"], ["Fintech"]),
    "real estate": ("Real estate", ["Property developer"], ["Construction"]),
    "construction": ("Construction", ["Contractor"], ["Real estate"]),
    "logistics": ("Logistics", ["Freight", "Shipping"], ["Transport"]),
    "retail": ("Retail", ["E-commerce"], ["Consumer goods"]),
    "e-commerce": ("E-commerce", ["Online retail"], ["Retail"]),
    "school": ("Education", ["School"], ["Training"]),
    "university": ("Education", ["University"], ["Training"]),
    "education": ("Education", ["School", "University"], ["Training"]),
    "hotel": ("Hospitality", ["Hotel"], ["Travel"]),
    "restaurant": ("Food and beverage", ["Restaurant"], ["Hospitality"]),
    "manufactur": ("Manufacturing", ["Factory"], ["Industrial"]),
    "telecom": ("Telecommunications", [], ["IT services"]),
    "insurance": ("Insurance", [], ["Financial services"]),
}
PLACES = {  # city -> country
    "dubai": "United Arab Emirates", "abu dhabi": "United Arab Emirates", "sharjah": "United Arab Emirates",
    "ajman": "United Arab Emirates", "ras al khaimah": "United Arab Emirates", "al ain": "United Arab Emirates",
    "fujairah": "United Arab Emirates", "riyadh": "Saudi Arabia", "jeddah": "Saudi Arabia", "doha": "Qatar",
    "muscat": "Oman", "manama": "Bahrain", "kuwait city": "Kuwait", "karachi": "Pakistan", "lahore": "Pakistan",
    "islamabad": "Pakistan", "london": "United Kingdom", "new york": "United States", "toronto": "Canada",
}
COUNTRIES = {"uae": "United Arab Emirates", "united arab emirates": "United Arab Emirates", "emirates": "United Arab Emirates",
             "saudi": "Saudi Arabia", "ksa": "Saudi Arabia", "qatar": "Qatar", "oman": "Oman", "bahrain": "Bahrain",
             "kuwait": "Kuwait", "pakistan": "Pakistan", "uk": "United Kingdom", "united kingdom": "United Kingdom",
             "usa": "United States", "united states": "United States", "canada": "Canada"}
GCC = ["United Arab Emirates", "Saudi Arabia", "Qatar", "Oman", "Bahrain", "Kuwait"]
SIGNALS = {"digital": "Digital transformation", "legacy": "Legacy HIS", "expan": "New facility",
           "new facilit": "New facility", "new branch": "New facility", "hiring": "Hiring IT", "cloud": "Cloud migration",
           "funding": "Recently funded", "funded": "Recently funded"}
_NUM = r"(\d+(?:[.,]\d+)?)\s*(k|m|million|b|billion)?"


def _n(num: str, unit: str | None) -> float:
    x = float(num.replace(",", ""))
    return x * {"k": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "billion": 1e9}.get((unit or "").lower(), 1)


def _range(text: str, noun: str) -> tuple[float | None, float | None] | None:
    t = text.lower()
    m = re.search(_NUM + r"\s*(?:-|to)\s*" + _NUM + r"\s*\+?\s*" + noun, t)
    if m:
        return _n(m.group(1), m.group(2)), _n(m.group(3), m.group(4))
    m = re.search(r"(?:over|more than|at least|above|min(?:imum)?)\s*" + _NUM + r"\s*" + noun, t) or \
        re.search(_NUM + r"\s*\+\s*" + noun, t) or re.search(_NUM + r"\s*" + noun + r"\s*(?:or more|\+|and above)", t)
    if m:
        return _n(m.group(1), m.group(2)), None
    m = re.search(r"(?:under|less than|below|up to|max(?:imum)?)\s*" + _NUM + r"\s*" + noun, t)
    if m:
        return None, _n(m.group(1), m.group(2))
    return None


def icp_from_text(text: str, llm: Callable[[str], str] | None = None) -> dict:
    t = " " + re.sub(r"\s+", " ", text.lower()) + " "
    attrs: list[dict] = []
    found = next((v for k, v in INDUSTRIES.items() if k in t), None)
    if not found and llm:
        try:
            word = llm(f"In one or two words, what industry is this customer description about? {text}\nIndustry:")
            word = re.sub(r"[^A-Za-z &-]", "", word).strip()[:40]
            if word:
                found = (word.title(), [], [])
        except Exception:
            pass
    if found:
        attrs.append({"field": "industry", "kind": "categorical", "weight": 9, "label": "Industry",
                      "values": [found[0], *found[1]], "related": found[2]})
    cities = [c.title() for c in PLACES if f" {c} " in t or f" {c}," in t]
    countries = sorted({COUNTRIES[k] for k in COUNTRIES if re.search(rf"\b{re.escape(k)}\b", t)} |
                       {PLACES[c.lower()] for c in cities} | (set(GCC) if re.search(r"\b(gcc|gulf)\b", t) else set()))
    if cities or countries:
        attrs.append({"field": "location", "kind": "location", "weight": 8, "label": "Location",
                      "values": cities, "countries": countries})
    emp = _range(text, r"(?:employees|staff|people|headcount)")
    if emp:
        attrs.append({"field": "employees", "kind": "range", "weight": 7, "label": "Company size",
                      "min": emp[0], "max": emp[1]})
    beds = _range(text, r"beds?")
    if beds:
        attrs.append({"field": "beds", "kind": "range", "weight": 5, "label": "Hospital size (beds)",
                      "min": beds[0], "max": beds[1]})
    rev = _range(text.replace("$", "").replace("usd", ""), r"(?:revenue|turnover|in revenue|annual revenue)")
    if rev:
        attrs.append({"field": "revenue_usd", "kind": "range", "weight": 4, "label": "Revenue", "min": rev[0], "max": rev[1]})
    if re.search(r"\bprivate(ly)?\b", t):
        attrs.append({"field": "ownership", "kind": "categorical", "weight": 6, "label": "Ownership",
                      "values": ["Private", "Private group"], "related": ["Public-private partnership"]})
    signals = sorted({v for k, v in SIGNALS.items() if k in t})
    if signals:
        attrs.append({"field": "tech_signals", "kind": "set", "weight": 5, "label": "Technology signals", "values": signals})
    exclusions = []
    if re.search(r"\b(no|not|exclude|excluding|except)\s+(government|public sector|govt)", t):
        exclusions.append({"field": "ownership", "op": "eq", "value": "Government", "text": "Government-owned excluded"})
    name = (found[0] if found else "Custom") + (f" in {', '.join(cities or countries)[:60]}" if (cities or countries) else "")
    return {"name": f"ICP: {name}", "description": text.strip()[:500], "is_default": False,
            "attributes": attrs, "exclusions": exclusions, "needs_text": ""}
