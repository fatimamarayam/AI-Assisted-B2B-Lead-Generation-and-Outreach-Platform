"""Email finder and verifier, built from public data only (no paid database, no LinkedIn).

Verifier checks, in order (same idea as Hunter's verifier): syntax, disposable domain, free webmail,
MX record, SMTP mailbox check (RCPT TO), and accept-all detection with a random address.
Many networks block outgoing port 25; then the SMTP step is skipped and the status is 'unknown'
when the MX record exists, never a guess of 'valid'.
"""
from __future__ import annotations

import random
import re
import smtplib
import string
from typing import Callable

EMAIL_RE = re.compile(r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
FIND_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
DISPOSABLE = {"mailinator.com", "10minutemail.com", "guerrillamail.com", "tempmail.com", "temp-mail.org",
              "yopmail.com", "trashmail.com", "getnada.com", "sharklasers.com", "dispostable.com", "maildrop.cc"}
WEBMAIL = {"gmail.com", "googlemail.com", "yahoo.com", "hotmail.com", "outlook.com", "live.com", "icloud.com",
           "aol.com", "proton.me", "protonmail.com", "gmx.com", "yandex.com", "zoho.com", "mail.com"}
GENERIC_BOXES = {"info", "contact", "hello", "enquiries", "enquiry", "inquiry", "admin", "office", "sales", "support",
                 "marketing", "hr", "careers", "jobs", "media", "press", "reception", "appointments", "feedback",
                 "customercare", "customerservice", "patient", "patients", "mail", "help", "booking"}
TITLE_WORDS = {"dr", "mr", "mrs", "ms", "prof", "eng", "sir"}

MxLookup = Callable[[str], list[str]]
SmtpProbe = Callable[[str, str], int | None]  # (mx_host, email) -> SMTP code, or None if unreachable


def dns_mx(domain: str) -> list[str]:
    import dns.resolver
    try:
        answers = dns.resolver.resolve(domain, "MX", lifetime=6)
        return [str(r.exchange).rstrip(".") for r in sorted(answers, key=lambda r: r.preference)]
    except Exception:
        return []


# A 5xx reply only means "no such mailbox" when it says so. Policy refusals (5.7.x, e.g. "client host blocked
# using Spamhaus", which the lab network gets from Outlook) say nothing about the mailbox: treated as unknown.
NO_MAILBOX = re.compile(r"5\.1\.[01]|user unknown|no such user|does not exist|recipient (address )?rejected|"
                        r"invalid recipient|mailbox (is )?unavailable|address rejected|not found", re.I)


def rcpt_meaning(code: int, message: str) -> int | None:
    return None if code >= 500 and not NO_MAILBOX.search(message) else code


def smtp_rcpt(mx_host: str, email: str, timeout: float = 8.0) -> int | None:
    try:
        with smtplib.SMTP(mx_host, 25, timeout=timeout) as s:
            s.ehlo_or_helo_if_needed()
            s.mail("verify@leadora.invalid")
            code, msg = s.rcpt(email)
            return rcpt_meaning(code, msg.decode("utf-8", "replace"))
    except Exception:
        return None


def is_generic(email: str) -> bool:
    return email.split("@")[0].lower().replace(".", "").replace("-", "") in GENERIC_BOXES


def verify_email(email: str, mx: MxLookup = dns_mx, probe: SmtpProbe | None = smtp_rcpt) -> dict:
    email = (email or "").strip()
    checks = {"syntax": False, "disposable": False, "webmail": False, "mx": False, "smtp": None, "accept_all": None}
    out = {"email": email, "status": "invalid", "score": 0, "checks": checks}
    if not EMAIL_RE.match(email):
        return out
    checks["syntax"] = True
    domain = email.split("@")[1].lower()
    if domain in DISPOSABLE:
        checks["disposable"] = True
        return {**out, "status": "disposable", "score": 5}
    checks["webmail"] = domain in WEBMAIL
    hosts = mx(domain)
    if not hosts:
        return {**out, "status": "invalid", "score": 0}
    checks["mx"] = True
    code = probe(hosts[0], email) if probe else None
    checks["smtp"] = code
    if code is None:  # port 25 blocked or server refused to talk: cannot be sure
        status, score = ("webmail", 60) if checks["webmail"] else ("unknown", 50)
        return {**out, "status": status, "score": score}
    if code >= 500:
        return {**out, "status": "invalid", "score": 2}
    fake = "".join(random.choices(string.ascii_lowercase, k=14)) + "@" + domain
    accept_all = (probe(hosts[0], fake) or 550) < 500
    checks["accept_all"] = accept_all
    if accept_all:
        return {**out, "status": "accept_all", "score": 70}
    return {**out, "status": "webmail" if checks["webmail"] else "valid", "score": 95 if code < 300 else 80}


def split_name(name: str) -> tuple[str, str]:
    words = [w for w in re.findall(r"[A-Za-z]+", name or "") if w.lower() not in TITLE_WORDS]
    if not words:
        return "", ""
    return words[0].lower(), (words[-1].lower() if len(words) > 1 else "")


PATTERNS = ["{first}.{last}", "{first}", "{f}{last}", "{first}{last}", "{f}.{last}", "{first}_{last}",
            "{last}.{first}", "{first}{l}", "{last}"]


def candidates(name: str, domain: str) -> list[tuple[str, str]]:
    first, last = split_name(name)
    if not first:
        return []
    out, seen = [], set()
    for p in PATTERNS:
        if ("{last}" in p or "{l}" in p) and not last:
            continue
        local = p.format(first=first, last=last, f=first[0], l=last[:1])
        if local not in seen:
            seen.add(local)
            out.append((p, f"{local}@{domain}"))
    return out


def detect_pattern(known: list[str], domain: str, names: dict[str, str] | None = None) -> str | None:
    """Guess the company's email format from personal addresses already seen on its website."""
    names = names or {}
    for e in known:
        local, d = e.lower().split("@", 1)
        if d != domain or is_generic(e) or e not in names:
            continue
        for p, cand in candidates(names[e], domain):
            if cand == e.lower():
                return p
    return None


def find_email(name: str, domain: str, pattern: str | None = None, mx: MxLookup = dns_mx,
               probe: SmtpProbe | None = smtp_rcpt, max_checks: int = 4) -> dict | None:
    """Try the company's known pattern first, then the most common formats; return the best candidate."""
    cands = candidates(name, domain)
    if pattern:
        cands.sort(key=lambda c: 0 if c[0] == pattern else 1)
    if not cands:
        return None
    best = None
    for i, (p, email) in enumerate(cands[:max_checks]):
        v = verify_email(email, mx, probe)
        if v["status"] == "valid":
            return {**v, "pattern": p, "confidence": 95}
        if v["status"] in ("invalid", "disposable"):
            continue
        if best is None:  # unknown / accept_all: the first (most likely) format is the best guess
            conf = 75 if pattern and p == pattern else (55 if i == 0 else 40)
            best = {**v, "pattern": p, "confidence": conf}
        if v["checks"]["smtp"] is None or v["status"] == "accept_all":
            break  # the server will not tell us more; stop probing
    return best


def emails_in_html(html: str, domain: str) -> list[str]:
    found = []
    for e in FIND_RE.findall(html.replace("%40", "@").replace("[at]", "@").replace("(at)", "@")):
        e = e.strip(".").lower()
        d = e.split("@")[1]
        if (d == domain or d.endswith("." + domain)) and not re.search(r"\.(png|jpe?g|gif|svg|webp)$", e) and e not in found:
            found.append(e)
    return found
