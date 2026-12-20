"""Source confidence (supervisor meeting, 20 Dec 2026): every fact shows how far its source can be trusted.

High   = the company's own website, or a government / regulator site (.gov, DHA, DOH, MOHAP).
Medium = trusted news (Gulf News, Khaleej Times, Reuters ...) and Wikipedia.
Low    = third-party content: forums and social media (Reddit, Quora, Facebook ...), data aggregators whose
         numbers are estimates (ZoomInfo, Owler ...), and any other unknown site.
A fact the user typed is shown as "User" (the user is responsible for it).
"""
from __future__ import annotations

from app.agents.research.graph import ESTIMATE_SITES, TRUSTED_NEWS, host, same_site

FORUM_SITES = ("reddit.com", "quora.com", "facebook.com", "instagram.com", "x.com", "twitter.com", "tiktok.com",
               "youtube.com", "medium.com", "blogspot.com", "wordpress.com", "tumblr.com", "pinterest.com",
               "glassdoor.com", "indeed.com", "yelp.com", "tripadvisor.com", "trustpilot.com", "stackexchange.com")
DIRECTORY_SITES = ("crunchbase.com", "dnb.com", "bayt.com", "yellowpages", "hidubai.com", "connect.ae")
GOV_HINTS = (".gov", ".gov.ae", "dha.gov.ae", "doh.gov.ae", "mohap.gov.ae", "wam.ae")


def _ends(h: str, sites: tuple[str, ...]) -> bool:
    return any(h == s or h.endswith("." + s) or h.endswith(s) for s in sites)


def source_confidence(url: str, domain: str | None = None, event_type: str | None = None,
                      origin: str = "agent") -> tuple[str, str]:
    """Return (level, reason). level is High | Medium | Low | User."""
    if origin == "user":
        return "User", "Entered by a user of this workspace"
    h = host(url)
    if not h:
        return "Low", "No web source"
    if _ends(h, FORUM_SITES):
        return "Low", "Third-party forum or social media post: not verified, check before use"
    if event_type == "estimate" or any(x in h for x in ESTIMATE_SITES):
        return "Low", "Data aggregator estimate, not the company's own figure"
    if same_site(url, domain):
        level, reason = "High", "The company's own website"
    elif any(g in h for g in GOV_HINTS):
        level, reason = "High", "Government or regulator website"
    elif _ends(h, TRUSTED_NEWS) or h.endswith("wikipedia.org"):
        level, reason = "Medium", "Trusted news site or Wikipedia"
    elif _ends(h, DIRECTORY_SITES):
        level, reason = "Medium", "Business directory listing"
    else:
        return "Low", "Third-party website, not verified"
    if event_type == "group_level":
        return "Medium", reason + " (figure is for the parent group, not this site)"
    return level, reason
