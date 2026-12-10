"""L2 search gateway: DuckDuckGo (ddgs metasearch) web and news search, free and keyless (SI-04).

Free search engines rate-limit heavy use. We retry once after a pause and, if it still fails, raise
SearchUnavailable so the agent can log the real reason instead of silently finding nothing.
"""
import time

from app.gateway.web import is_blocked, repair_text

RETRY_PAUSE_S = 5


class SearchUnavailable(Exception):
    pass


def _call(kind: str, query: str, max_results: int) -> list[dict]:
    from ddgs import DDGS

    last = None
    for attempt in range(2):
        try:
            fn = DDGS().text if kind == "text" else DDGS().news
            return fn(query, max_results=max_results) or []
        except Exception as e:  # rate limit, timeout, no results error
            last = e
            if "no results" in str(e).lower():
                return []
            if attempt == 0:
                time.sleep(RETRY_PAUSE_S)
    raise SearchUnavailable(f"search failed ({type(last).__name__}: {str(last)[:120]})")


def web_search(query: str, max_results: int = 8) -> list[dict]:
    hits = _call("text", query, max_results)
    return [{"title": repair_text(h.get("title", "")), "url": h.get("href", ""), "snippet": repair_text(h.get("body", ""))}
            for h in hits if str(h.get("href", "")).startswith("http") and not is_blocked(h["href"])]


def news_search(query: str, max_results: int = 5) -> list[dict]:
    hits = _call("news", query, max_results)
    return [{"title": repair_text(h.get("title", "")), "url": h.get("url", ""), "snippet": repair_text(h.get("body", "")),
             "date": h.get("date", "")} for h in hits
            if str(h.get("url", "")).startswith("http") and not is_blocked(h["url"])]
