"""FR-M02-02: suggest the seller's business profile from its own website. Nothing is saved here:
the user sees every suggested field, edits it and saves the profile as usual."""
import re
from collections.abc import Callable

from pydantic import BaseModel, Field

PAGES = ["", "/about", "/about-us", "/services", "/solutions"]


class ProfileSuggestion(BaseModel):
    company_name: str = Field(default="", description="The company's own name")
    industry: str = Field(default="", description="What the company does, in 2-5 words")
    headquarters: str = Field(default="", description="City, Country of the head office, if stated")
    services: list[str] = Field(default_factory=list, description="Up to 6 services or products, short")
    value_proposition: str = Field(default="", description="One sentence: the value it offers its customers")
    differentiators: list[str] = Field(default_factory=list, description="Up to 4 things that make it different")


PROMPT = """You read a company's own website. Fill in its business profile using ONLY what the pages say.
Leave a field empty when the pages do not say it. Do not invent clients, numbers or awards.

WEBSITE PAGES:
{pages}"""


def site_root(website: str) -> str:
    w = website.strip()
    if not re.match(r"https?://", w):
        w = "https://" + w
    m = re.match(r"(https?://[^/]+)", w)
    return m.group(1) if m else w


def suggest_profile(website: str, fetch: Callable[[str], str | None], llm: Callable[[str], ProfileSuggestion]) -> dict:
    root = site_root(website)
    texts, used = [], []
    for path in PAGES:
        try:
            t = fetch(root + path)
        except Exception:
            t = None
        if t and t not in texts:
            texts.append(t[:3000])
            used.append(root + path)
        if len(texts) >= 3:
            break
    if not texts:
        return {"suggestion": None, "sources": [], "message": "The website could not be read. Fill the profile by hand."}
    s = llm(PROMPT.format(pages="\n\n---\n\n".join(texts)))
    s.services, s.differentiators = s.services[:6], s.differentiators[:4]
    return {"suggestion": s.model_dump(), "sources": used, "message": "Check every field before saving."}


def default_llm(prompt: str) -> ProfileSuggestion:
    from app.gateway.llm import chat_model
    return chat_model("extract").with_structured_output(ProfileSuggestion).invoke(prompt)


def default_fetch(url: str) -> str | None:
    from app.gateway.web import fetch_text
    return fetch_text(url)
