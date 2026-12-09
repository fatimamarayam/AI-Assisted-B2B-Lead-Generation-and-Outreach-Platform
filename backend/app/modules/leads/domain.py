"""Domain normalisation for de-duplication (SDD 4.4 step 1)."""
from urllib.parse import urlparse


def normalise_domain(url_or_domain: str | None) -> str | None:
    if not url_or_domain or not url_or_domain.strip():
        return None
    s = url_or_domain.strip().lower()
    if "://" not in s:
        s = "http://" + s
    host = urlparse(s).hostname or ""
    if host.startswith("www."):
        host = host[4:]
    return host or None
