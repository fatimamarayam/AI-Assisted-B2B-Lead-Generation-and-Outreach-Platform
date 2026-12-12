"""Discovery agent (FR-M04-05): find NEW companies that fit the default ICP.

ICP -> search queries -> search hits -> candidate companies (name + own website) -> new leads with
origin "Discovered". Rule-based on purpose (fast on a laptop, explainable): directories, news sites,
LinkedIn and "Top 10" list pages are skipped, every candidate must mention an ICP industry word, and a
domain that is already a lead is never added twice."""
import os
import re
import time
from urllib.parse import quote_plus

from sqlalchemy import select

from app.agents.research.graph import DIRECTORY_SITES, GENERIC_WORDS, host
from app.core.db import SessionLocal
from app.modules.leads.models import Company
from app.modules.research.models import Job
from app.modules.scoring.service import default_icp

NOT_COMPANY_SITES = DIRECTORY_SITES + (
    "linkedin.com", "lnkd.in", "gulfnews.com", "khaleejtimes.com", "thenationalnews.com", "zawya.com",
    "arabianbusiness.com", "wam.ae", "bloomberg.com", "reuters.com", "forbes.com", "tripadvisor.com",
    "google.com", "bing.com", "duckduckgo.com", "wikimedia.org", "dha.gov.ae", "doh.gov.ae", "mohap.gov.ae",
    "okadoc.com", "practo.com", "justdial.com", "yellowpages", "dubizzle.com", "medium.com", "reddit.com",
    "quora.com", "pinterest.com", "tiktok.com", "statista.com", "revelio", "growjo.com", "tracxn.com")
LIST_PAGE = re.compile(r"(^\s*\d+\s)|\b(top\s*\d+|best\s+\d*|list of|directory|near|ranking|vs\.?|compare)\b", re.I)
SPLIT_TITLE = re.compile(r"\s+[-|–—:•]\s+|\s*\|\s*")


def queries_from_icp(icp) -> list[str]:
    industries, places, countries = [], [], []
    for a in icp.attributes if icp else []:
        if a.get("kind") == "categorical" and a.get("field") == "industry":
            industries += a.get("values", [])
        if a.get("kind") == "location":
            places += a.get("values", [])
            countries += a.get("countries", [])
    industries = industries[:3] or ["company"]
    where = places[:4] or countries[:1] or [""]
    return [f"{i} {w}".strip() for w in where for i in industries]


def industry_words(icp) -> list[str]:
    out = []
    for a in icp.attributes if icp else []:
        if a.get("kind") == "categorical" and a.get("field") == "industry":
            out += [v.lower() for v in a.get("values", []) + a.get("related", [])]
    return out


def place_words(icp) -> list[str]:
    out = []
    for a in icp.attributes if icp else []:
        if a.get("kind") == "location":
            out += [v.lower() for v in a.get("values", []) + a.get("countries", [])]
    return out


def candidate(hit: dict, words: list[str], places: list[str] | None = None) -> dict | None:
    """A search hit that looks like a company's own website in an ICP location, or None.
    Search results depend on where the computer is, so the place must be named (a test from another
    country returned hospitals in Charlotte, NC for 'Hospital Dubai')."""
    h = host(hit.get("url", ""))
    if not h or any(s in h for s in NOT_COMPANY_SITES) or h.endswith(".gov") or ".gov." in h:
        return None
    title, snippet = hit.get("title", ""), hit.get("snippet", "")
    if LIST_PAGE.search(title):
        return None
    text = f"{title} {snippet}".lower()
    if words and not any(re.search(r"\b" + re.escape(w) + r"s?\b", text) for w in words):
        return None
    where = f"{text} {h}"
    if places and not any(re.search(r"\b" + re.escape(p) + r"\b", where) for p in places) \
            and not (("uae" in places or "united arab emirates" in places) and h.endswith(".ae")):
        return None
    domain = h[4:] if h.startswith("www.") else h
    parts = [re.sub(r"(?i)^(welcome to|home)\s+", "", p.strip()).strip() for p in SPLIT_TITLE.split(title) if p.strip()]
    name = name_from(parts, domain)
    tokens = re.findall(r"[a-z0-9&.]+", name.lower())
    by_domain = re.sub(r"[^a-z0-9]", "", name.lower()) in domain.replace("-", "") or name.isupper()
    if not by_domain and (not tokens or all(t in GENERIC_WORDS or t in {"in", "of", "uae", "dubai", "best"} for t in tokens)):
        return None  # "Hospital in Dubai" is a description, not a company name
    return {"name": name, "domain": domain, "snippet": snippet[:300]}


SLOGAN = re.compile(r"(?i)^(our|your|we|welcome|home|about|discover|find|book|get|the best|best|caring|leading|"
                    r"excellence|quality|world|start|official)\b|\b(starts? here|for you|with us|near you)\b")


def name_from(parts: list[str], domain: str) -> str:
    """The company name from a page title: the part that matches the domain ('Reem Hospital' for
    reemhospital.com, 'Sheikh Shakhbout Medical City' for ssmc.ae by its initials). A slogan such as
    'Your Health Journey Starts Here' is never a name; then the domain itself names the company (laptop test)."""
    stem = domain.split(".")[0].lower()
    ok = [p for p in parts if 2 < len(p) <= 60 and not SLOGAN.search(p)]
    for p in ok:
        compact = re.sub(r"[^a-z0-9]", "", p.lower())
        initials = "".join(w[0] for w in re.findall(r"[A-Za-z]+", p) if w[0].isupper()).lower()
        if compact and (compact in stem or stem in compact or initials == stem or
                        (len(stem) >= 3 and initials.startswith(stem))):
            return p
    if len(stem) <= 5:
        return stem.upper()  # seha.ae -> SEHA, uhs.ae -> UHS
    return ok[0] if ok else stem.title()


def discover(db, workspace_id: str, limit: int, search, pause: float = 1.0, on_add=None) -> list[Company]:
    icp = default_icp(db, workspace_id)
    words, places = industry_words(icp), place_words(icp)
    have = {d for (d,) in db.execute(select(Company.domain).where(Company.workspace_id == workspace_id)) if d}
    added: list[Company] = []
    for q in queries_from_icp(icp):
        if len(added) >= limit:
            break
        try:
            hits = search(q)
        except Exception:
            hits = []
        for hit in hits:
            c = candidate(hit, words, places)
            if not c or c["domain"] in have:
                continue
            url = f"https://duckduckgo.com/?q={quote_plus(q)}"
            lead = Company(workspace_id=workspace_id, name=c["name"], domain=c["domain"], origin="Discovered",
                           status="New", description=f"{c['snippet']}\n\nFound by the Discovery agent. Source: {url}")
            db.add(lead)
            db.commit()
            have.add(c["domain"])
            added.append(lead)
            if on_add:
                on_add(lead)
            if len(added) >= limit:
                break
        time.sleep(pause)  # be polite to the search provider (FR-M05-08)
    return added


def run_discover_job(job_id: str, workspace_id: str, limit: int, search, pause: float | None = None) -> None:
    pause = float(os.environ.get("DISCOVER_PAUSE", "1")) if pause is None else pause
    db = SessionLocal()
    try:
        job = db.get(Job, job_id)
        job.status = "Running"
        db.commit()

        def on_add(lead):
            job.done += 1
            job.items = {**job.items, lead.id: f"Added: {lead.name}"}
            db.commit()

        discover(db, workspace_id, limit, search, pause, on_add)
        job.total = job.done
        job.status = "Done"
        db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        job = db.get(Job, job_id)
        job.status, job.items = "Failed", {**job.items, "error": str(e)[:300]}
        db.commit()
    finally:
        db.close()
