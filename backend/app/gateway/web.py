"""L2 web gateway: every outbound page fetch goes through here (SDD 2.1, FR-M05-08, NFR-PRIV-03).

- LinkedIn (and any domain in BLOCKED_DOMAINS) is never fetched by agents.
- robots.txt is checked before fetching a page.
- At most 1 request per second per domain.
"""
import re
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


def is_private_host(h: str) -> bool:
    """SSRF guard (security review, Dec 12): a lead's 'website' must never make the server fetch its own
    network (localhost, Ollama on :11434, the router, cloud metadata 169.254.169.254)."""
    import ipaddress
    import socket
    if not h or h == "localhost" or h.endswith((".local", ".internal", ".localhost")):
        return True
    try:
        addrs = {ai[4][0] for ai in socket.getaddrinfo(h, None)}
    except OSError:
        return False  # unknown names are not fetched anyway
    for a in addrs:
        ip = ipaddress.ip_address(a.split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast \
                or ip.is_unspecified:
            return True
    return False


def is_blocked(url: str) -> bool:
    h = host_of(url)
    return any(h == d or h.endswith("." + d) for d in BLOCKED_DOMAINS) or is_private_host(h)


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
        if any(is_blocked(str(x.url)) for x in [*r.history, r]):
            return None  # a redirect into the local network or to LinkedIn is not followed
        if r.status_code in (401, 403, 429):
            raise SiteRefused(f"{host_of(url)} refused automated access (HTTP {r.status_code})")
        if r.status_code != 200 or "html" not in r.headers.get("content-type", ""):
            return None
        text = trafilatura.extract(decode_html(r), include_comments=False, include_tables=True)
        return repair_text(text) if text else None


_CONT = "[\u0080-\u00bf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2013\u2014\u2018-\u201e\u2020-\u2022\u2026\u2030\u2039\u203a\u20ac\u2122]"
_MOJIBAKE = re.compile("[\u00c2-\u00f4]" + _CONT + "{1,3}")


def _to_bytes(t: str) -> bytes:
    out = bytearray()
    for ch in t:
        try:
            out += ch.encode("cp1252")
        except UnicodeEncodeError:
            out += ch.encode("latin-1")  # C1 controls such as \x80 that cp1252 leaves undefined
    return bytes(out)


def repair_text(text: str) -> str:
    """Undo UTF-8 that was read as Windows-1252/Latin-1 ("group\u00e2\u0080\u0099s" -> "group\u2019s")
    (lab PC test, Dec 10). Only runs that decode to valid UTF-8 are changed."""
    if not text:
        return text
    def fix(m: re.Match) -> str:
        try:
            return _to_bytes(m.group(0)).decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            return m.group(0)
    return _MOJIBAKE.sub(fix, text)


def decode_html(r: httpx.Response) -> str:
    """Pages that send no charset header were decoded as Latin-1; most sites are UTF-8."""
    if "charset" in r.headers.get("content-type", "").lower():
        return r.text
    try:
        return r.content.decode("utf-8")
    except UnicodeDecodeError:
        return r.text


def fetch_html(url: str) -> str | None:
    """Raw HTML of a page (for mailto links that text extraction drops). Same robots, SSRF and pacing rules."""
    if is_blocked(url):
        return None
    with httpx.Client(follow_redirects=True, timeout=TIMEOUT_S, headers={"User-Agent": USER_AGENT}) as client:
        if not robots_allows(url, client):
            return None
        _wait_turn(host_of(url))
        try:
            r = client.get(url)
        except httpx.HTTPError:
            return None
        if any(is_blocked(str(x.url)) for x in [*r.history, r]) or r.status_code != 200:
            return None
        return decode_html(r) if "html" in r.headers.get("content-type", "") else None
