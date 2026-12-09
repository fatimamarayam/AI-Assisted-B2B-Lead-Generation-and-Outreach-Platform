"""L2 search gateway: DuckDuckGo web and news search, free and keyless (SI-04)."""
from app.gateway.web import is_blocked


def web_search(query: str, max_results: int = 5) -> list[dict]:
    from ddgs import DDGS

    try:
        hits = DDGS().text(query, max_results=max_results) or []
    except Exception:  # search provider down or rate limited: research continues with less data
        return []
    return [{"title": h.get("title", ""), "url": h.get("href", ""), "snippet": h.get("body", "")}
            for h in hits if str(h.get("href", "")).startswith("http") and not is_blocked(h["href"])]


def news_search(query: str, max_results: int = 5) -> list[dict]:
    from ddgs import DDGS

    try:
        hits = DDGS().news(query, max_results=max_results) or []
    except Exception:
        return []
    return [{"title": h.get("title", ""), "url": h.get("url", ""), "snippet": h.get("body", ""),
             "date": h.get("date", "")} for h in hits
            if str(h.get("url", "")).startswith("http") and not is_blocked(h["url"])]
