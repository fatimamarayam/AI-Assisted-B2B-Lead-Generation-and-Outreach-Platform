"""Rule-based fact checker (FR-M07-03). Deterministic, so it can be tested.

Every number (e.g. 150, 2026, 1,500, 30%) in the email must appear in the prospect's facts or in
the seller's profile. Anything else is reported as an unsupported claim.
"""
import re

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?%?")


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip("%") for n in _NUM.findall(text)}


# Numbers in the meeting request ("a 15-minute call", "30 mins", "1 hour", "2 days") are about the sender's
# request, not claims about the prospect, so they are not checked (D-26, found in run #8).
_MEETING_NUMBER = re.compile(r"\b\d{1,3}\s*-?\s*(minutes?|mins?|hours?|hrs?|days?|weeks?)\b", re.I)


def check_claims(subject: str, body: str, fact_texts: list[str], seller_texts: list[str]) -> list[str]:
    body = _MEETING_NUMBER.sub(" ", body)
    subject = _MEETING_NUMBER.sub(" ", subject)
    known = set()
    for t in fact_texts + seller_texts:
        known |= _numbers(t)
    problems = []
    for n in sorted(_numbers(subject + " " + body)):
        if n not in known:
            problems.append(f"The number '{n}' is not supported by any researched fact.")
    return problems


MIN_BODY_WORDS = 30


def check_length(body: str, max_words: int = 150) -> list[str]:
    n = len(re.findall(r"\w+", body))
    if n < MIN_BODY_WORDS:
        return [f"The email body is too short ({n} words). Regenerate it or write more."]
    if n > max_words + 40:
        return [f"The email body is too long ({n} words, limit {max_words})."]
    return []


# --- Claims about the seller (found in real test ST-01 run #3) ---------------------------------------
# The model wrote "we specialise ... particularly in respiratory medicine" because the prospect's industry
# tag said so. A sentence where the seller describes its own speciality may only use words from the
# seller's business profile (or common sector words). Words that come from the prospect's facts are flagged.

_CLAIM = re.compile(r"specializ|specialis|particularly|expert|expertise|focus(ed|es)? on|dedicated to|leader in|leading")
_SELF = re.compile(r"\b(we|our|us)\b")
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n+")
_COMMON = {
    "about", "advanced", "after", "around", "based", "better", "business", "businesses", "company", "companies",
    "customers", "digital", "efficiency", "enhance", "experience", "growth", "help", "helping", "improve",
    "innovative", "modern", "offering", "offerings", "operational", "organisations", "organizations", "partner",
    "particularly", "provide", "providers", "providing", "quality", "services", "software", "solutions",
    "specialise", "specialize", "support", "systems", "tailored", "teams", "their", "these", "those", "through",
    "which", "while", "would", "years", "yours", "theirs", "ours",
    # sector words a seller to this industry may always use
    "hospital", "clinic", "healthcare", "health", "medical", "patient", "provider", "doctor", "nurse",
}


def _stem(w: str) -> str:
    return w[:-2] if w.endswith("es") and len(w) > 5 else w[:-1] if w.endswith("s") and len(w) > 4 else w


def _vocab(texts: list[str]) -> set[str]:
    return {_stem(w) for t in texts for w in re.findall(r"[a-z]+", t.lower())}


def check_sender_claims(body: str, fact_texts: list[str], seller_texts: list[str], seller_name: str = "") -> list[str]:
    seller_words = _vocab(seller_texts) | {_stem(w) for w in _COMMON}
    prospect_words = _vocab(fact_texts)
    problems = []
    for sentence in _SENTENCE.split(body):
        low = sentence.lower()
        about_them = re.sub(r"\byour (\w+ )?(focus|expertise|specialt|speciali[sz])\w*", "", low)  # their speciality, fine
        if not (_CLAIM.search(about_them) and (_SELF.search(low) or (seller_name and seller_name.lower() in low))):
            continue
        ours = re.sub(r"\b(your|their|its)\s+(?:[\w']+\s+){0,3}[\w']+", " ", low)  # "your group's hospitals" is about them
        bad = sorted({w for w in re.findall(r"[a-z]{5,}", ours)
                      if _stem(w) in prospect_words and _stem(w) not in seller_words})
        if bad:
            problems.append("The email says your company specialises in '" + ", ".join(bad) +
                            "', but your business profile does not mention it. Describe only your real services.")
    return problems


# --- Dangling opener (found in real test ST-01 run #5) -------------------------------------------------
# "As a leading tertiary care facility in Ras Al Khaimah, I understand..." makes the sender the hospital.
# Track-record claims need proof points in the business profile (lab PC run, Dec 10: "we have successfully
# helped other hospitals in the region" with no proof points at all).
_TRACK_RECORD = re.compile(
    r"\b(we|our team|our company|our solutions?)\b[^.!?\n]{0,40}\b(have|has|'ve)\s+(successfully\s+)?"
    r"(helped|worked with|partnered with|supported|served|delivered|assisted|enabled|implemented)\b"
    r"|\b(our|existing|many|several|other)\s+(clients|customers|partners)\b"
    r"|\b(proven track record|track record|case stud(y|ies)|trusted by)\b", re.I)


def check_proof_claims(body: str, proof_points: list[dict]) -> list[str]:
    """Without proof points in the profile the email may not claim past clients or results."""
    if any((p.get("title") or p.get("result")) if isinstance(p, dict) else str(p).strip() for p in proof_points or []):
        return []
    m = _TRACK_RECORD.search(body)
    if not m:
        return []
    return [f"Claim about past clients or results not in the business profile: \"{m.group(0).strip()}\" "
            "(add a proof point to the profile or remove the claim)"]


_DANGLING = re.compile(r"(?:^|[.!?]\s+|\n)\s*As (?:a|an|the|one of the) [^,.!?\n]{3,120},\s*(I|we)\b", re.I)
_GENERIC_SUBJECT = re.compile(r"^(enhance|improve|boost|transform|elevate|streamline|optimi[sz]e|revolutioni[sz]e)\b"
                              r"[\w\s]*\b(operations|business|healthcare|services|solutions|efficiency)\b", re.I)


def check_style(subject: str, body: str, company: str = "", subject_too: bool = True) -> list[str]:
    """Dangling opener blocks approval; a generic subject only triggers a rewrite (subject_too=True)."""
    problems = []
    m = _DANGLING.search(body)
    if m:
        problems.append(f"The sentence starting '{m.group(0).strip()[:60]}...' says the sender is the prospect. "
                        "Rewrite it so the prospect is the subject (e.g. 'As a ..., {company} ...').".replace("{company}", company or "the company"))
    if subject_too and _GENERIC_SUBJECT.search(subject.strip()) and (not company or company.lower() not in subject.lower()):
        problems.append("The subject is generic. Mention the company or its specific need.")
    return problems


# --- Greeting and signature (run #6: the draft had neither; the profile signature was never added) -----
_SIGN_OFF = re.compile(r"\n\s*(best regards|kind regards|warm regards|regards|sincerely|best wishes|many thanks)\b"
                       r"[\s\S]*$", re.I)
_GREETING = re.compile(r"^\s*(dear|hello|hi|good (morning|afternoon|day))\b[^\n]*", re.I)


def ensure_greeting_and_signature(body: str, greeting: str, signature: str) -> str:
    body = body.strip()
    if not _GREETING.match(body):
        body = f"{greeting}\n\n{body}"
    sig = signature.strip()
    if sig:  # replace whatever sign-off the model wrote with the profile's real signature
        body = _SIGN_OFF.sub("", body).rstrip()
        body = f"{body}\n\n{sig}"
    return body


# --- Multi-site claims need a fact (lab run on 5.5: "across your group's hospitals" with no such fact) ---------
_MULTI_SITE = re.compile(r"\b(across|all of|each of|between) (your|their|its|the) (?:[\w']+ ){0,2}?"
                         r"(hospitals|sites|branches|facilities|locations|clinics|centres|centers|campuses)\b", re.I)
_MULTI_FACT = re.compile(r"\b(\d+|several|multiple|network of|group of|chain of)\s+(?:\w+\s+){0,2}?"
                         r"(hospitals|sites|branches|facilities|locations|clinics|centres|centers|campuses)\b", re.I)


def check_multi_site(body: str, facts: list[dict]) -> list[str]:
    """The email may only talk about several sites when a fact says the prospect has several."""
    m = _MULTI_SITE.search(body)
    if not m:
        return []
    if any(f.get("field") == "locations_count" or _MULTI_FACT.search(f"{f.get('value', '')} {f.get('quote', '')}") for f in facts):
        return []
    return [f'"{m.group(0)}" assumes several sites, but no researched fact says so. Talk about the one organisation instead.']
