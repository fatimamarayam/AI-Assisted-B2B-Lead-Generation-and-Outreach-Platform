"""Rule-based fact checker (FR-M07-03). Deterministic, so it can be tested.

Every number (e.g. 150, 2026, 1,500, 30%) in the email must appear in the prospect's facts or in
the seller's profile. Anything else is reported as an unsupported claim.
"""
import re

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?%?")


def _numbers(text: str) -> set[str]:
    return {n.replace(",", "").rstrip("%") for n in _NUM.findall(text)}


def check_claims(subject: str, body: str, fact_texts: list[str], seller_texts: list[str]) -> list[str]:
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
