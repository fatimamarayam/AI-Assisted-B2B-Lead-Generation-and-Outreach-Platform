"""Company Research agent (M05, SDD 3.2).

A LangGraph workflow: plan -> find_website -> gather (read_website + search_web in parallel) -> extract -> verify.
Each step is small so it works with a local 3B-7B model. The `verify` step drops any fact whose
quote is not found in the fetched text, so the agent cannot invent facts (FR-M05-04).

External calls are injected through `ResearchTools`, so tests run without internet or an LLM.
"""
from __future__ import annotations

import html
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from dataclasses import dataclass
from typing import Callable, TypedDict
from urllib.parse import urljoin

from langgraph.graph import END, START, StateGraph

from app.agents.research.prompts import EXTRACT_V1, PROMPT_VERSION
from app.agents.research.schema import ExtractedFact, Extraction

MAX_FETCHES = 12  # SDD 3.2 limits
MAX_SEARCHES = 5
BUDGET_S = 90
SITE_PAGES = ["", "about", "about-us", "leadership", "our-leadership", "management", "board-of-directors",
              "who-we-are", "contact", "contact-us", "careers", "news"]  # leadership pages name the CEO (eval #1)
MAX_CHARS_PER_SOURCE = 2500
MAX_TOTAL_CHARS = 20000  # about 5k tokens, fits the 8k context with the prompt and answer
TRIGGER_MAX_AGE_YEARS = 2  # trigger events must be recent (last ~24 months)
MAX_SOURCES_TO_LLM = 12  # the best sources only: 30 snippets made a CPU-only run take 400 s


@dataclass
class ResearchTools:
    search: Callable[[str], list[dict]]
    news: Callable[[str], list[dict]]
    fetch: Callable[[str], str | None]
    extract: Callable[[str, list[dict]], list[ExtractedFact]]


GENERIC_WORDS = {"llc", "l.l.c", "fz", "fzco", "fze", "pjsc", "ltd", "limited", "inc", "co", "company", "the", "and", "&",
                 "group", "hospital", "hospitals", "clinic", "clinics", "medical", "centre", "center", "healthcare",
                 "health", "care", "solutions", "services"}
DIRECTORY_SITES = ("owler.com", "contactout.com", "zoominfo.com", "rocketreach.co", "crunchbase.com", "dnb.com",
                   "apollo.io", "signalhire.com", "wikipedia.org", "facebook.com", "instagram.com", "x.com",
                   "twitter.com", "youtube.com", "yelp.com", "glassdoor.com", "indeed.com", "bayt.com")
TRUSTED_NEWS = ("gulfnews.com", "khaleejtimes.com", "thenationalnews.com", "zawya.com", "wam.ae", "arabianbusiness.com",
                "gulfbusiness.com", "healthcare.gov.ae", "dha.gov.ae", "doh.gov.ae", "mohap.gov.ae", "reuters.com")


def name_tokens(company: str) -> list[str]:
    words = re.findall(r"[a-z0-9]+", company.lower())
    distinct = [w for w in words if w not in GENERIC_WORDS]
    return distinct or words


def is_relevant(company: str, text: str) -> bool:
    """A search hit is about this company only if all of its name words appear (drops 'RAK Ceramics',
    'RAF Hospital' when looking for 'RAK Hospital')."""
    t = " " + re.sub(r"[^a-z0-9]+", " ", text.lower()) + " "
    words = re.findall(r"[a-z0-9]+", company.lower())
    return all(f" {w} " in t for w in words if w not in {"llc", "fz", "fzco", "fze", "pjsc", "ltd", "inc", "the"})


def host(url: str) -> str:
    m = re.match(r"https?://(?:www\.)?([^/:]+)", url or "")
    return m.group(1).lower() if m else ""


def same_site(url: str, domain: str | None) -> bool:
    h = host(url)
    return bool(domain) and (h == domain or h.endswith("." + domain))


class ResearchState(TypedDict, total=False):
    company: str
    hints: list[dict]  # ICP values to look for, e.g. [{"field": "industry", "values": ["Hospital"]}]
    domain: str | None
    started: float
    queries: list[str]
    docs: list[dict]  # {url, text}
    facts: list[dict]
    dropped: int
    log: list[str]
    fetches: int
    searches: int


EMPTY_VALUE = re.compile(r"^(not\s+(specified|available|mentioned|found|known|disclosed|stated|provided)|unknown|"
                         r"n/?a|none|null|nil|-+|tbd|no data|no information)\.?$", re.I)


def source_rank(url: str, domain: str | None) -> int:
    """0 = the company's own site, 1 = trusted news or Wikipedia, 2 = business directories, 3 = anything else."""
    h = host(url)
    if same_site(url, domain):
        return 0
    if h.endswith(TRUSTED_NEWS) or h.endswith("wikipedia.org"):
        return 1
    if h.endswith(DIRECTORY_SITES):
        return 2
    return 3


def rank_sources(docs: list[dict], domain: str | None) -> list[dict]:
    return sorted(docs, key=lambda d: source_rank(d["url"], domain))  # stable: search order kept within a rank


def _over_budget(s: ResearchState) -> bool:
    return time.monotonic() - s["started"] > BUDGET_S


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip().lower()


# --- Right company (evaluation #1: "Prime Healthcare Group" became the US Prime Healthcare) ----------------
OTHER_PLACES = ["united states", "usa", "u.s.", "america", "american", "california", "texas", "new york", "florida",
                "united kingdom", "uk", "england", "london", "india", "indian", "canada", "australia", "egypt",
                "saudi arabia", "ksa", "qatar", "kuwait", "oman", "bahrain", "pakistan", "jordan", "lebanon",
                "germany", "france", "singapore", "malaysia", "philippines", "nigeria", "kenya", "south africa"]


def target_places(hints: list[dict]) -> list[str]:
    """Countries and cities the ICP looks for, e.g. ['united arab emirates', 'uae', 'dubai', ...]."""
    return [v.lower() for h in hints if h["field"] in ("country", "city") for v in h["values"]]


def _mentions_place(text: str, place: str) -> bool:
    return re.search(r"(?<![a-z])" + re.escape(place) + r"(?![a-z])", text) is not None


def wrong_place(text: str, targets: list[str]) -> bool:
    """True when a source talks about another country and never about the ICP's places."""
    if not targets:
        return False
    low = text.lower()
    if any(_mentions_place(low, t) for t in targets):
        return False
    return any(_mentions_place(low, p) for p in OTHER_PLACES if p not in targets)


# --- Employees (evaluation #1: doctor and bed counts were reported as employees) -------------------------
_STAFF_WORDS = re.compile(r"\b(employ\w*|staff|workforce|personnel|people|team members|headcount|workers|"
                          r"caregivers|professionals)\b", re.I)
_NOT_STAFF = re.compile(r"\d[\d,.+]*\s*(?:\w+\s+){0,2}(doctors?|physicians?|consultants?|specialists?|nurses?|beds?|"
                        r"facilities|clinics|hospitals|branches|centres|centers|locations|patients|visits)\b", re.I)


_TOP_ROLE = re.compile(r"\b(ceo|chief executive|managing director|md|founder|co-founder|chairman|chairperson|president|"
                       r"general manager|executive director|group ceo)\b", re.I)


_NOT_TOP = re.compile(r"\b(vice|vp|svp|evp|deputy|assistant|associate|regional|senior vice|head of)\b", re.I)


def top_decision_maker(value: str) -> bool:
    """Only the top person (CEO, MD, founder...) and only one person per fact (evaluation #2).
    'Senior Vice President' contains 'president' but is not the top person (evaluation #3)."""
    if value.count(" - ") > 1 or ";" in value or re.search(r"\band\b.*\band\b", value):
        return False
    return bool(_TOP_ROLE.search(value)) and not _NOT_TOP.search(value)


_HONORIFIC = re.compile(r"^(dr|mr|mrs|ms|prof|sheikh|sir)\.?\s+", re.I)
_CAP = (r"(?!(?:Chief|Founder|Group|Managing|Director|Chairman|Chairperson|President|Executive|Officer|The|Said|"
        r"Hospital|Healthcare|Health|Medical|Clinic|Clinics)\b)[A-Z][a-z][\w'.-]*")  # a name word, not a title


def full_name(value: str, quote: str) -> str | None:
    """'Hein - CEO' is only part of a name (evaluation #3). Complete it from the quote
    ('Hein van Eck, CEO') or return None when the quote has no fuller name."""
    name, sep, role = value.partition(" - ")
    words = _HONORIFIC.sub("", name.strip()).split()
    if len(words) >= 2:
        return value
    if not words:
        return None
    w = re.escape(words[0])
    m = re.search(rf"(?:(?:Dr|Prof)\.?\s+)?(?:{_CAP}\s+(?:(?:van|von|de|al|bin|el)\s+)?)?{w}(?:\s+(?:(?:van|von|de|al|bin|el)\s+)?{_CAP})?",
                  quote or "")
    if not m:
        return None
    full = m.group(0).strip()
    if len(_HONORIFIC.sub("", full).split()) < 2 or full.split()[-1].lower() in {"ceo", "chief", "the", "founder"}:
        return None
    return f"{full}{sep}{role}" if sep else full


def employee_number(value: str) -> str | None:
    """'in the range of 2,047 to 2,132' -> '2089'; '7,519 employees' -> '7519'; None when no number."""
    from app.modules.leads.importer import to_int
    n = to_int(value)
    return str(n) if n else None


_NOT_PEOPLE_UNIT = re.compile(r"^\s*(?:%|°|percent|degrees?|celsius|years?|months?|days?|hours?|minutes?|km|kilomet\w*|miles?|"
                              r"sq|square|beds?|rooms?|floors?|storeys?|aed|usd|dhs|dirhams?|dollars?|million|billion)\b", re.I)
_STAFF_NEAR = re.compile(r"^\s*\+?\s*(?:\w+\s+){0,2}?(employ\w*|staff|workforce|personnel|people|team members|headcount|"
                         r"workers|caregivers|professionals)\b", re.I)


def number_is_staff(n: str, quote: str) -> bool:
    """The number must be followed (within 3 words) by a staff word in the quote, and not by a unit:
    "temperatures above 40 degrees" is not a staff count (lab PC run on 4.15)."""
    pattern = r"(?<![\d,.])" + r"[,.]?".join(n) + r"(?!\d)"  # "1200" also matches "1,200"
    for m in re.finditer(pattern, quote):
        rest = quote[m.end():]
        if _NOT_PEOPLE_UNIT.match(rest):
            continue
        if _STAFF_NEAR.match(rest):
            return True
    return False


def plausible_employees(value: str, quote: str) -> bool:
    if _NOT_STAFF.search(value):
        return False
    n = employee_number(value)
    if n is None:
        return False
    if int(n) < 50 and not _STAFF_WORDS.search(value):  # "28" was a clinic count (evaluation #2)
        return False
    if _NOT_PEOPLE_UNIT.match(value[len(re.match(r"[^\d]*[\d,.]+", value).group(0)):] if re.match(r"[^\d]*[\d,.]+", value) else ""):
        return False
    if quote and not number_is_staff(n, quote) and not _STAFF_WORDS.search(value):
        return False  # the quote must tie the number to people, not to degrees, beds or years
    return bool(_STAFF_WORDS.search(value) or (_STAFF_WORDS.search(quote) and not _NOT_STAFF.search(quote)))


def clean_value(field: str, value: str) -> str:
    v = value.strip()
    if v.startswith("[") and v.endswith("]"):  # "[2,047, 2,119, 2,132]": the model returned a list
        v = v[1:-1].split(", ")[0].strip(" '\"")
    return v


def too_old(text: str) -> bool:
    """True when every year in the text is more than TRIGGER_MAX_AGE_YEARS ago (D-23)."""
    years = [int(y) for y in re.findall(r"\b(19\d\d|20\d\d)\b", text)]
    return bool(years) and max(years) < date.today().year - TRIGGER_MAX_AGE_YEARS


# --- Place facts must be proved by their quote (lab PC test, Dec 10: "UAE" was saved with a quote that only
# talked about Arabian Healthcare Group) ---------------------------------------------------------------------
PLACE_FIELDS = ("country", "city")
PLACE_ALIASES = {"uae": ["uae", "u.a.e", "united arab emirates", "emirates"],
                 "united arab emirates": ["uae", "u.a.e", "united arab emirates", "emirates"],
                 "ksa": ["ksa", "saudi arabia"], "saudi arabia": ["ksa", "saudi arabia"],
                 "usa": ["usa", "united states", "u.s."], "united states": ["usa", "united states", "u.s."],
                 "uk": ["uk", "united kingdom"], "united kingdom": ["uk", "united kingdom"]}


# A city settles its country (evaluation #3: DISC had city Dubai but no country).
CITY_COUNTRY = {**{c: "uae" for c in ["dubai", "abu dhabi", "sharjah", "ajman", "al ain", "ras al khaimah",
                                       "fujairah", "umm al quwain"]},
                **{c: "saudi arabia" for c in ["riyadh", "jeddah", "dammam", "mecca", "makkah", "medina", "khobar"]},
                **{c: "pakistan" for c in ["karachi", "lahore", "islamabad", "rawalpindi", "peshawar", "multan",
                                           "faisalabad", "quetta", "mianwali"]},
                **{c: "qatar" for c in ["doha"]}, **{c: "oman" for c in ["muscat"]},
                **{c: "bahrain" for c in ["manama"]}, **{c: "kuwait" for c in ["kuwait city"]}}


def country_from_city(city_fact: dict, hints: list[dict]) -> dict | None:
    """Country fact from a city fact, written the way the ICP writes it ('United Arab Emirates')."""
    country = CITY_COUNTRY.get(city_fact["value"].strip().lower())
    if not country:
        return None
    value = country.upper() if country == "uae" else country.title()
    for h in hints:
        if h["field"] == "country":
            for v in h["values"]:
                if v.lower() in PLACE_ALIASES.get(country, [country]) or v.lower() == country:
                    value = h.get("canonical", {}).get(v, v)
                    break
    return {**city_fact, "field": "country", "value": value, "event_type": "derived"}


# The company's own name says what it is (evaluation #3: "Aster Clinics" was saved as "Hospital").
def industry_from_name(company: str, hints: list[dict]) -> str | None:
    low = " " + company.lower() + " "
    for h in hints:
        if h["field"] == "industry":
            for v in sorted(h["values"], key=len, reverse=True):
                if re.search(r"\b" + re.escape(v.lower()) + r"s?\b", low):
                    return v
    return None


def place_words(value: str, hints: list[dict]) -> list[str]:
    """All spellings that prove a place value: the value itself, known aliases, and ICP values with that meaning."""
    v = value.strip().lower()
    words = {v, *PLACE_ALIASES.get(v, [])}
    for h in hints:
        if h["field"] in PLACE_FIELDS:
            canon = {k.lower(): c.lower() for k, c in h.get("canonical", {}).items()}
            meaning = canon.get(v, v)
            for x in h["values"]:
                if canon.get(x.lower(), x.lower()) == meaning:  # "United Arab Emirates" and "UAE" mean the same
                    words.add(x.lower())
    return [w for w in words if w]


def place_supported(value: str, quote: str, hints: list[dict]) -> bool:
    low = quote.lower()
    return any(_mentions_place(low, w) for w in place_words(value, hints))


def sentence_with(text: str, words: list[str], limit: int = 300) -> str | None:
    """The first sentence of text that names one of words, cut to a window around the match."""
    for sentence in re.split(r"(?<=[.!?])\s+", text):
        low = sentence.lower()
        for w in words:
            m = re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", low)
            if m:
                return window(sentence, m.start(), limit)
    return None


def window(sentence: str, at: int, limit: int = 300) -> str:
    """Cut a long sentence to at most limit characters around position at, on word boundaries."""
    sentence = sentence.strip()
    if len(sentence) <= limit:
        return sentence
    start = max(0, min(at - limit // 2, len(sentence) - limit))
    piece = sentence[start:start + limit]
    if start > 0:
        piece = piece.split(" ", 1)[-1]
    if start + limit < len(sentence):
        piece = piece.rsplit(" ", 1)[0]
    return piece.strip()


# --- Technology signals from the company's own site (lab PC run, Dec 10: none were ever found) ---------------
_TECH = re.compile(r"\b(telemedicine|telehealth|tele-consultation|teleconsultation|mobile app|patient portal|"
                   r"online (?:appointment|booking|consultation)s?|electronic (?:medical|health) records?|EMR|EHR|"
                   r"digital transformation|artificial intelligence|AI-powered|robotic surgery|smart hospital|paperless|"
                   r"cloud-based|e-?pharmacy)\b", re.I)


def tech_signals_from(docs: list[dict], domain: str | None, limit: int = 2) -> list[dict]:
    """Rule step: sentences on the company's own website that name a digital service become cited signals."""
    out, seen = [], set()
    for d in docs:
        if not same_site(d["url"], domain):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", d["text"]):
            m = _TECH.search(sentence)
            if not m or m.group(1).lower() in seen or len(sentence) < 20:
                continue
            seen.add(m.group(1).lower())
            out.append({"field": "tech_signal", "value": window(sentence, m.start(), 120),
                        "quote": window(sentence, m.start()), "source_url": d["url"], "event_type": None})
            if len(out) >= limit:
                return out
    return out


_STAFF_COUNT = re.compile(r"(?:over|more than|nearly|about|around|approximately|some)?\s*\d[\d,.]*\s*(?:\+|k|thousand)?\s*"
                          r"(?:\w+\s+){0,2}(?:employees|staff|staff members|team members|people|workforce|caregivers|"
                          r"healthcare professionals)\b", re.I)


_GROUP_WORDS = re.compile(r"\b(the group|group employs|across the group|network of|parent company|holding company|"
                          r"group-wide|our group|healthcare group|hospitals? group)\b", re.I)


def group_level(company: str, quote: str) -> bool:
    """A count for the parent group, not the lead itself (lab PC run on 4.16: 650 staff of Arabian Healthcare Group
    was saved for RAK Hospital). Not flagged when the lead is itself the group."""
    return bool(_GROUP_WORDS.search(quote)) and not re.search(r"\bgroup\b", company, re.I)


ESTIMATE_SITES = ("revelio", "zoominfo.com", "rocketreach.co", "owler.com", "growjo.com", "leadiq.com", "apollo.io",
                  "signalhire.com", "contactout.com", "dnb.com", "craft.co", "6sense.com", "datanyze.com")


def is_estimate_source(url: str) -> bool:
    """Staff counts from data aggregators are model estimates, not the company's own figure (lab run on 5.4)."""
    return any(x in host(url) for x in ESTIMATE_SITES)


def employees_from(company: str, docs: list[dict], domain: str | None) -> dict | None:
    """Rule step: "a team of over 1,200 staff" on the company's site (or a page about it) becomes a cited count."""
    for d in docs:
        if not (same_site(d["url"], domain) or is_relevant(company, d["text"])):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", d["text"]):
            for m in _STAFF_COUNT.finditer(sentence):
                value = m.group(0).strip()
                if plausible_employees(value, sentence) and int(employee_number(value)) >= 20:
                    q = window(sentence, m.start())
                    return {"field": "employees", "value": employee_number(value), "quote": q,
                            "source_url": d["url"],
                            "event_type": "group_level" if group_level(company, q) else "estimate" if is_estimate_source(d["url"]) else None}
    return None


_BEDS = re.compile(r"\b(\d{2,4}(?:,\d{3})?)\s*[- ]?\s*(?:\+\s*)?(?:in-?patient\s+|inpatient\s+|licensed\s+)?beds?\b|"
                   r"\bbed\s+capacity\s+of\s+(\d{2,4}(?:,\d{3})?)\b", re.I)


def beds_from(company: str, docs: list[dict], domain: str | None) -> dict | None:
    """Rule step (20 Dec meeting: hospital leads need their size): '250-bed hospital' on the company's own
    site, or on a page about this company, becomes a cited bed count."""
    for d in sorted(docs, key=lambda d: 0 if same_site(d["url"], domain) else 1):
        if not (same_site(d["url"], domain) or is_relevant(company, d["text"])):
            continue
        for sentence in re.split(r"(?<=[.!?])\s+", d["text"]):
            m = _BEDS.search(sentence)
            if m:
                n = int((m.group(1) or m.group(2)).replace(",", ""))
                if 10 <= n <= 5000:
                    q = window(sentence, m.start())
                    return {"field": "beds", "value": str(n), "quote": q, "source_url": d["url"],
                            "event_type": "group_level" if group_level(company, q) else None}
    return None


def corroborated(value: str, docs: list[dict]) -> bool:
    """A name from an ordinary website is accepted when at least two different websites name the same person
    (evaluation #1: the real CEOs were dropped because they appeared only on non-official sites)."""
    name = value.split(" - ")[0].strip().lower()
    name = re.sub(r"^(dr|mr|ms|mrs|prof)\.?\s+", "", name)
    if len(name.split()) < 2:
        return False
    hosts = {host(d["url"]) for d in docs if name in re.sub(r"\s+", " ", d["text"].lower())}
    return len(hosts) >= 2


def build_graph(tools: ResearchTools):
    def plan(s: ResearchState) -> ResearchState:
        c = s["company"]
        country = next((h["values"][0] for h in s.get("hints", []) if h["field"] == "country" and h["values"]), "")
        where = f" {country}" if country and not s.get("domain") else ""  # no website: anchor to the ICP country
        year = date.today().year
        return {"queries": [f"{c}{where} CEO", f"{c}{where} number of employees", f"{c}{where} expansion {year}",
                            f"{c}{where} chief executive officer"],
                "docs": [], "log": [], "fetches": 0, "searches": 0}

    def find_website(s: ResearchState) -> ResearchState:
        if s.get("domain"):
            return {"log": s["log"] + [f"website given: {s['domain']}"]}
        try:
            country = next((h["values"][0] for h in s.get("hints", []) if h["field"] == "country" and h["values"]), "")
            hits = tools.search(f"{s['company']} {country} official website".replace("  ", " "))
        except Exception as e:
            return {"domain": None, "searches": s["searches"] + 1, "log": s["log"] + [f"website search: {e}"]}
        tokens = name_tokens(s["company"])
        domain = None
        for h in hits:
            d = host(h["url"])
            if d and not any(d.endswith(x) for x in DIRECTORY_SITES) and any(t in d for t in tokens):
                domain = d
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
                if "refused automated access" in str(e):
                    log.append("website blocks bots; using search and news results instead")
                    break
                continue
            if text and all(d["text"] != text for d in docs):
                docs.append({"url": url, "text": text[:MAX_CHARS_PER_SOURCE]})
        return {"docs": docs, "fetches": fetches, "log": log + [f"read {len(docs)} site pages"]}

    def search_web(s: ResearchState) -> ResearchState:
        docs, searches, log = list(s["docs"]), s["searches"], list(s["log"])
        # place check only when the website is unknown: then a same-name company abroad is the main risk
        targets = [] if s.get("domain") else target_places(s.get("hints", []))
        country = next((h["values"][0] for h in s.get("hints", []) if h["field"] == "country" and h["values"]), "")
        first = f"{s['company']} {country}" if country and not s.get("domain") else s["company"]
        queries = [first] + s["queries"]
        other = 0  # the plain name first: usually the best results
        room = max(0, MAX_SEARCHES - searches)
        queries = queries[:room] if not _over_budget(s) else []

        def run_search(q):
            try:
                return q, tools.search(q), None
            except Exception as e:
                return q, [], e

        def run_news():
            try:
                return tools.news(s["company"]), None
            except Exception as e:
                return [], e

        # 2 workers (speed, supervisor feedback 18 Dec); the gateway still keeps 1 request/s per domain
        with ThreadPoolExecutor(max_workers=2) as pool:
            news_future = pool.submit(run_news) if not _over_budget(s) else None
            results = list(pool.map(run_search, queries))
            news_result = news_future.result() if news_future else None
        for q, hits, err in results:
            searches += 1
            if err is not None:
                log.append(f"search '{q}': {err}")
                continue
            kept = 0
            for h in hits[:6]:
                text = html.unescape(f"{h['title']}. {h.get('snippet', '')}")
                if h.get("snippet") and (same_site(h["url"], s.get("domain")) or is_relevant(s["company"], text)):
                    if not same_site(h["url"], s.get("domain")) and wrong_place(text, targets):
                        other += 1  # same name, another country: a different company
                        continue
                    docs.append({"url": h["url"], "text": text})
                    kept += 1
            log.append(f"search '{q}': {len(hits)} results, {kept} about this company")
        if news_result is not None:
            searches += 1
            news, err = news_result
            if err is not None:
                log.append(f"news: {err}")
            else:
                kept = 0
                for h in news[:5]:
                    text = html.unescape(f"{h.get('date', '')} {h['title']}. {h.get('snippet', '')}")
                    if is_relevant(s["company"], text) and not wrong_place(text, targets):
                        docs.append({"url": h["url"], "text": text})
                        kept += 1
                log.append(f"news: {len(news)} results, {kept} about this company")
        seen, unique = set(), []
        for d in docs:
            if d["url"] not in seen:
                seen.add(d["url"])
                unique.append(d)
        if other:
            log.append(f"{other} results dropped: same name but another country")
        return {"docs": unique, "searches": searches, "log": log + [f"{len(unique)} relevant sources collected"]}

    def gather(s: ResearchState) -> ResearchState:
        """Read the website and search the web at the same time (they do not depend on each other)."""
        with ThreadPoolExecutor(max_workers=2) as pool:
            site_f = pool.submit(read_website, s)
            web_f = pool.submit(search_web, s)
            site, web = site_f.result(), web_f.result()
        docs, seen = [], set()
        for d in site.get("docs", []) + web.get("docs", []):  # site pages first
            if d["url"] not in seen:
                seen.add(d["url"])
                docs.append(d)
        site_log = site.get("log", s["log"])[len(s["log"]):]
        web_log = web.get("log", s["log"])[len(s["log"]):]
        return {"docs": docs, "fetches": site.get("fetches", s["fetches"]), "searches": web.get("searches", s["searches"]),
                "log": s["log"] + site_log + web_log}

    def extract(s: ResearchState) -> ResearchState:
        if not s["docs"]:
            return {"facts": [], "log": s["log"] + ["no sources, nothing extracted"]}
        docs, total = [], 0
        for d in rank_sources(s["docs"], s.get("domain")):  # best first, within the model's context window
            if len(docs) >= MAX_SOURCES_TO_LLM or total + len(d["text"]) > MAX_TOTAL_CHARS:
                break
            docs.append(d)
            total += len(d["text"])
        facts = tools.extract(s["company"], docs)
        return {"facts": [f.model_dump() for f in facts],
                "log": s["log"] + [f"{len(docs)} of {len(s['docs'])} sources sent to the AI", f"{len(facts)} facts proposed"]}

    def verify(s: ResearchState) -> ResearchState:
        by_url = {d["url"]: _norm(d["text"]) for d in s["docs"]}
        kept, dropped = [], 0
        untrusted = 0
        empty = 0
        old = 0
        not_staff = 0
        weak = 0
        raw_by_url = {d["url"]: d["text"] for d in s["docs"]}
        for f in s.get("facts", []):
            if EMPTY_VALUE.match(str(f.get("value", "")).strip()):  # "Not specified" is not a fact (D-15)
                empty += 1
                continue
            text = by_url.get(f["source_url"])
            if not (text and len(f["quote"]) >= 8 and _norm(f["quote"]) in text):
                dropped += 1
                continue
            f = {**f, "value": clean_value(f["field"], str(f.get("value", "")))}
            if f["field"] in PLACE_FIELDS and not place_supported(f["value"], f["quote"], s.get("hints", [])):
                better = sentence_with(raw_by_url.get(f["source_url"], ""), place_words(f["value"], s.get("hints", [])))
                if not better:
                    weak += 1  # the quote does not name the place, and the page never does either
                    continue
                f["quote"] = better  # same page, but the sentence that really names the place
            if f["field"] == "employees":
                if not plausible_employees(f["value"], f["quote"]):
                    not_staff += 1  # "1,732 doctors" is not the number of employees
                    continue
                f["value"] = employee_number(f["value"])  # one plain number
                f["event_type"] = ("group_level" if group_level(s["company"], f["quote"])
                                   else "estimate" if is_estimate_source(f["source_url"]) else None)
            if f["field"] == "decision_maker" and not top_decision_maker(f["value"]):
                untrusted += 1  # a list of people or a non-top role (HR chief, SVP) is not the decision maker
                continue
            if f["field"] == "decision_maker":
                whole = full_name(f["value"], f.get("quote", ""))
                if not whole:
                    untrusted += 1  # a surname alone ('Hein - CEO') cannot be used to address anyone
                    continue
                f["value"] = whole
            if f["field"] == "trigger_event" and too_old(f"{f.get('value', '')} {f.get('quote', '')}"):
                old += 1  # a 2009 lab opening is not a reason to write today (D-23)
                continue
            if f["field"] == "decision_maker":  # names only from the company's own site or trusted news (C-03)
                h = host(f["source_url"])
                if not (same_site(f["source_url"], s.get("domain")) or any(h.endswith(t) for t in TRUSTED_NEWS)
                        or corroborated(f["value"], s["docs"])):
                    untrusted += 1
                    continue
            kept.append(f)
        kept += derive_from_sources(s, kept)
        if not any(f["field"] == "country" for f in kept):
            city = next((f for f in kept if f["field"] == "city"), None)
            derived = country_from_city(city, s.get("hints", [])) if city else None
            kept += [derived] if derived else []
        named = industry_from_name(s["company"], s.get("hints", []))
        ind = next((f for f in kept if f["field"] == "industry"), None)
        if named and ind and named.lower().rstrip("s") not in ind["value"].lower():
            q = next((sent for d in s["docs"] for sent in re.split(r"(?<=[.!?])\s+", d["text"])
                      if s["company"].lower() in sent.lower()), None)
            if q:
                kept.insert(kept.index(ind), {**ind, "value": named, "quote": q[:300], "event_type": "derived"})
        if not any(f["field"] == "employees" for f in kept):
            staff = employees_from(s["company"], s["docs"], s.get("domain"))
            kept += [staff] if staff else []
        if not any(f["field"] == "beds" for f in kept):
            beds = beds_from(s["company"], s["docs"], s.get("domain"))
            kept += [beds] if beds else []
        if not any(f["field"] == "tech_signal" for f in kept):
            kept += tech_signals_from(s["docs"], s.get("domain"))
        return {"facts": kept, "dropped": dropped + untrusted + weak,
                "log": s["log"] + [f"{len(kept)} facts kept, {dropped} dropped (quote not in source), "
                                   f"{untrusted} names dropped (untrusted source), {old} trigger events older than "
                                   f"{TRIGGER_MAX_AGE_YEARS} years dropped, {not_staff} doctor/bed counts dropped as employees, "
                                   f"{weak} place facts dropped (quote does not name the place)"]}

    def derive_from_sources(s: ResearchState, kept: list[dict]) -> list[dict]:
        """Rule step: if a source sentence about the company names an ICP value (e.g. 'hospital', 'UAE'),
        record it as a cited fact. Fills industry/country/city when the small LLM missed them."""
        have = {f["field"] for f in kept}
        out = []
        for hint in s.get("hints", []):
            field = hint["field"]
            if field in have:
                continue
            found = None
            for d in s["docs"]:
                about = same_site(d["url"], s.get("domain")) or is_relevant(s["company"], d["text"])
                if not about:
                    continue
                for sentence in re.split(r"(?<=[.!?])\s+", d["text"]):
                    low = " " + sentence.lower() + " "
                    for v in hint["values"]:
                        m = re.search(r"\b" + re.escape(v.lower()) + r"s?\b", low)
                        if m:
                            found = {"field": field, "value": hint.get("canonical", {}).get(v, v),
                                     "quote": window(sentence, max(0, m.start() - 1)), "source_url": d["url"],
                                     "event_type": None}
                            break
                    if found:
                        break
                if found:
                    break
            if found:
                out.append(found)
        return out

    g = StateGraph(ResearchState)
    for name, fn in [("plan", plan), ("find_website", find_website), ("gather", gather),
                     ("extract", extract), ("verify", verify)]:
        g.add_node(name, fn)
    g.add_edge(START, "plan")
    g.add_edge("plan", "find_website")
    g.add_edge("find_website", "gather")
    g.add_edge("gather", "extract")
    g.add_edge("extract", "verify")
    g.add_edge("verify", END)
    return g.compile()


def run_research(company: str, domain: str | None, tools: ResearchTools, hints: list[dict] | None = None) -> dict:
    graph = build_graph(tools)
    return graph.invoke({"company": company, "domain": domain, "hints": hints or [], "started": time.monotonic()})


def hints_from_icp(icp) -> list[dict]:
    """Turn ICP attributes into words to look for in sources."""
    if icp is None:
        return []
    out = []
    for a in icp.attributes:
        if a["kind"] == "categorical" and a["field"] in ("industry", "ownership"):
            vals = a.get("values", []) + a.get("related", [])
            if vals:
                out.append({"field": a["field"], "values": vals})
        if a["kind"] == "location":
            if a.get("values"):
                out.append({"field": "city", "values": a["values"]})
            if a.get("countries"):
                c = a["countries"]
                out.append({"field": "country", "values": c, "canonical": {v: c[0] for v in c}})
    return out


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
