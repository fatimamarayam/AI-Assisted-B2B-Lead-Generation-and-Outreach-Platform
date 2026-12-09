"""L2 web gateway: every outbound page fetch goes through here (SDD 2.1, FR-M05-08, NFR-PRIV-03).

- LinkedIn (and any domain in BLOCKED_DOMAINS) is never fetched by agents.
- robots.txt is checked before fetching a page.
- At most 1 request per second per domain.
"""
import threading
import time
import urllib.robotparser
from urllib.parse import urlparse

import httpx
import trafilatura

USER_AGENT = "LeadoraResearchBot/0.1 (academic project)"
BLOCKED_DOMAINS = ("linkedin.com", "lnkd.in")
MIN_INTERVAL_S = 1.0
TIMEOUT_S = 15

_last_hit: dict[str, float] = {}
_robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
_lock = threading.Lock()


class BlockedURL(Exception):
    pass


class SiteRefused(Exception):
    """The site answered 401/403/429 (e.g. Cloudflare bot protection). We respect that and do not retry."""


def host_of(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def is_blocked(url: str) -> bool:
    h = host_of(url)
    return any(h == d or h.endswith("." + d) for d in BLOCKED_DOMAINS)


def _wait_turn(host: str) -> None:
    with _lock:
        now = time.monotonic()
        wait = _last_hit.get(host, 0) + MIN_INTERVAL_S - now
        _last_hit[host] = max(now, _last_hit.get(host, 0) + MIN_INTERVAL_S)
    if wait > 0:
        time.sleep(wait)


def robots_allows(url: str, client: httpx.Client | None = None) -> bool:
    p = urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _robots:
        rp = urllib.robotparser.RobotFileParser()
        try:
            r = (client or httpx).get(base + "/robots.txt", timeout=TIMEOUT_S, headers={"User-Agent": USER_AGENT})
            rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            _robots[base] = rp
        except httpx.HTTPError:
            _robots[base] = None  # robots.txt unreachable: treat as allowed, like most crawlers
    rp = _robots[base]
    return True if rp is None else rp.can_fetch(USER_AGENT, url)


def fetch_text(url: str) -> str | None:
    """Return the main readable text of a page, or None if not allowed or not reachable."""
    if is_blocked(url):
        raise BlockedURL(f"Agents may not fetch {host_of(url)}")
    with httpx.Client(follow_redirects=True, timeout=TIMEOUT_S, headers={"User-Agent": USER_AGENT}) as client:
        if not robots_allows(url, client):
            return None
        _wait_turn(host_of(url))
        try:
            r = client.get(url)
        except httpx.HTTPError:
            return None
        if r.status_code in (401, 403, 429):
            raise SiteRefused(f"{host_of(url)} refused automated access (HTTP {r.status_code})")
        if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
            return None
        return trafilatura.extract(r.text, include_comments=False, include_tables=True) or None
