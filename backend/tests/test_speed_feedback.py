"""Supervisor feedback 18 Dec: research must be faster, and the dashboard shows per-lead fit scores."""
import time

from app.agents.research.graph import ResearchTools, run_research
from app.gateway.llm import PROVIDERS


def test_website_and_search_run_at_the_same_time():
    pause = 0.2

    def slow_fetch(url):
        time.sleep(pause)
        return None

    def slow_search(q):
        time.sleep(pause)
        return []

    def slow_news(q):
        time.sleep(pause)
        return []

    tools = ResearchTools(search=slow_search, news=slow_news, fetch=slow_fetch, extract=lambda c, d: [])
    t0 = time.monotonic()
    out = run_research("Acme Hospital", "acme.example", tools)
    took = time.monotonic() - t0
    # sequential: 12 page fetches + 5 searches + 1 news = 18 x 0.2 s = 3.6 s; parallel is about 12 x 0.2 s
    assert took < 3.0
    assert out["fetches"] == 12 and out["searches"] == 6  # 5 web searches + 1 news
    assert any("news" in line for line in out["log"])


def test_groq_default_is_a_free_fast_model():
    assert PROVIDERS["groq"][1] == "openai/gpt-oss-20b"
