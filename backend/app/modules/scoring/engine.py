"""Leadora scoring engine (M06). Plain deterministic Python, no LLM (SDD DD-03, FR-M06-02).

FitScore = w_r * RuleScore + w_s * SemanticScore
RuleScore = sum((w_i / sum(w_j)) * m_i * 100) over attributes with weight > 0
m_i in [0, 1] is how well the lead matches attribute i (SDD 4.3).
"""
from __future__ import annotations

import html
import re

from dataclasses import dataclass, field
from typing import Any

HOT, WARM = 75.0, 50.0
W_RULE, W_SEMANTIC = 0.6, 0.4


@dataclass
class Attribute:
    field: str  # lead field name, e.g. "industry"
    kind: str  # categorical | range | location | set
    weight: float  # 0..10, 0 = ignored (FR-M03-02)
    values: list[str] = field(default_factory=list)  # categorical/set/location(cities)
    related: list[str] = field(default_factory=list)  # categorical: partial (0.5) matches
    countries: list[str] = field(default_factory=list)  # location: same-country partial match
    min: float | None = None  # range
    max: float | None = None
    label: str = ""


@dataclass
class Exclusion:
    field: str
    op: str  # eq | in | lt | gt
    value: Any
    text: str = ""

    def matches(self, lead: dict) -> bool:
        v = lead.get(self.field)
        if v is None:
            return False
        if self.op == "eq":
            return _norm(v) == _norm(self.value)
        if self.op == "in":
            return _norm(v) in {_norm(x) for x in self.value}
        if self.op == "lt":
            return float(v) < float(self.value)
        if self.op == "gt":
            return float(v) > float(self.value)
        raise ValueError(f"Unknown exclusion operator: {self.op}")


@dataclass
class Reason:
    attribute: str
    direction: str  # "+" or "-"
    points: float
    detail: str
    source_url: str | None = None


@dataclass
class ScoreResult:
    fit_score: float
    rule_score: float
    semantic_score: float | None
    tier: str
    completeness: float
    needs_research: bool
    reasons: list[Reason]


def _norm(v: Any) -> str:
    return html.unescape(str(v)).strip().lower()


_SPLIT = re.compile(r"\s*[,;|/]\s*|\s+&\s+")


def _parts(v: str) -> list[str]:
    """'Hospitals and Health Care, Hospitals & Clinics' -> the whole text plus each listed part."""
    return [v] + [p for p in _SPLIT.split(v) if p and p != v]


def _mentions(text: str, term: str) -> bool:
    """Whole-word match that also accepts a plural ('hospitals' mentions 'hospital')."""
    return re.search(r"\b" + re.escape(term) + r"(s|es)?\b", text) is not None


def _categorical(value: Any, values: list, related: list) -> float:
    """Best match over the label and each listed part. Within one part an exact related value wins over a
    word match ('Public-private partnership' is related, not 'Private', D-11), but across parts the best part
    counts ('Healthcare, Tertiary Care Hospital' matches 'Hospital', lab run on 5.3)."""
    want = {_norm(x) for x in values}
    near = {_norm(x) for x in related}

    def part_score(p: str) -> float:
        if p in want:
            return 1.0
        if p in near:
            return 0.5
        if any(_mentions(p, w) for w in want):
            return 1.0
        if any(_mentions(p, w) for w in near):
            return 0.5
        return 0.0
    return max(part_score(p) for p in _parts(_norm(value)))


# Researched signals are free text ("Launched telemedicine services in 2025"), ICP signals are labels
# ("Digital transformation"). These words link the two (lab PC run, Dec 10: tech signals never matched).
SIGNAL_WORDS = {
    "digital transformation": r"digital|telemedicine|telehealth|mobile app|\bapp\b|online (booking|appointment|portal)|"
                              r"patient portal|e-?health|electronic (medical|health) record|\bemr\b|\behr\b|"
                              r"artificial intelligence|\bai\b|automation|cloud|smart hospital|paperless",
    "new facility": r"new (facility|hospital|wing|branch|clinic|centre|center|building|campus)|opened|opening|"
                    r"inaugurat|expansion|expand|launch(ed)? (a|its|the) new",
    "hiring it": r"hiring|recruit|vacanc|job opening",
    "legacy his": r"legacy|outdated|paper-based|manual process|replac\w* (its|the) (his|system)|old system",
    "cloud migration": r"cloud|aws|azure|google cloud|migrat",
}


def signal_matches(have: str, want: str) -> bool:
    """True when a researched signal is evidence for an ICP signal label."""
    h, w = _norm(have), _norm(want)
    if h == w or w in h:
        return True
    if w == "hiring it":
        return bool(re.search(SIGNAL_WORDS[w], h)) and bool(re.search(r"\bit\b|software|developer|engineer|digital|data", h))
    pattern = SIGNAL_WORDS.get(w)
    if pattern:
        return bool(re.search(pattern, h))
    words = [x for x in re.findall(r"[a-z0-9]+", w) if len(x) > 2]
    return bool(words) and all(x in h for x in words)


def match(attr: Attribute, value: Any) -> float | None:
    """Return m in [0, 1], or None when the lead has no value for this field."""
    if value is None or value == "" or value == []:
        return None
    if attr.kind == "categorical":
        return _categorical(value, attr.values, attr.related)
    if attr.kind == "range":
        x = float(value)
        lo = attr.min if attr.min is not None else float("-inf")
        hi = attr.max if attr.max is not None else float("inf")
        if lo <= x <= hi:
            return 1.0
        # linear decay to 0 at 50% outside the range
        if x < lo:
            gap, span = lo - x, 0.5 * lo
        else:
            gap, span = x - hi, 0.5 * hi
        return max(0.0, 1.0 - gap / span) if span > 0 else 0.0
    if attr.kind == "location":
        city, country = (value.get("city"), value.get("country")) if isinstance(value, dict) else (value, None)
        cities = {_norm(x) for x in attr.values}
        # 'Al Qusaidat, Ras Al Khaimah' is in Ras Al Khaimah: match any comma part of the city (run #6)
        if city and ({_norm(city)} | {_norm(p) for p in re.split(r"[,/|]", city)}) & cities:
            return 1.0
        if country and _norm(country) in {_norm(x) for x in attr.countries}:
            return 0.7
        return 0.0
    if attr.kind == "set":
        if not attr.values:
            return 0.0
        have = [str(x) for x in (value if isinstance(value, list) else [value])]
        hit = [w for w in attr.values if any(signal_matches(h, w) for h in have)]
        return len(hit) / len(attr.values)
    raise ValueError(f"Unknown attribute kind: {attr.kind}")


def tier_for(score: float, hot: float = HOT, warm: float = WARM) -> str:
    return "Hot" if score >= hot else "Warm" if score >= warm else "Cold"


def score_lead(
    lead: dict,
    attributes: list[Attribute],
    exclusions: list[Exclusion] | None = None,
    semantic_score: float | None = None,
    sources: dict[str, str] | None = None,
    hot: float = HOT,
    warm: float = WARM,
) -> ScoreResult:
    sources = sources or {}
    for rule in exclusions or []:
        if rule.matches(lead):
            return ScoreResult(0.0, 0.0, semantic_score, "Disqualified", 0.0, False,
                               [Reason(rule.field, "-", 0.0, rule.text or f"Excluded: {rule.field} {rule.op} {rule.value}")])

    active = [a for a in attributes if a.weight > 0]
    total_w = sum(a.weight for a in active)
    if total_w == 0:
        raise ValueError("ICP needs at least one attribute with weight above 0.")

    rows = []  # (attr, m, points, max_points)
    present_w = 0.0
    for a in active:
        m = match(a, lead.get(a.field))
        max_pts = a.weight / total_w * 100
        if m is not None:
            present_w += a.weight
        rows.append((a, m, (m or 0.0) * max_pts, max_pts))

    rule_score = round(sum(r[2] for r in rows), 2)
    completeness = round(present_w / total_w, 3)
    if semantic_score is None:  # semantic part not available yet: rule score only
        fit = rule_score
    else:
        fit = round(W_RULE * rule_score + W_SEMANTIC * semantic_score, 2)

    tier = tier_for(fit, hot, warm)
    needs_research = completeness < 0.5
    if needs_research and tier == "Hot":
        tier = "Warm"  # FR-M06-06: weak data is never Hot

    def detail(a: Attribute, m: float | None) -> str:
        name = a.label or a.field
        if m is None:
            return f"{name}: unknown"
        v = lead.get(a.field)
        if isinstance(v, dict):
            v = ", ".join(str(x) for x in v.values() if x)
        elif isinstance(v, list):
            v = ", ".join(map(str, v))
        return f"{name}: {v}"

    positives = sorted([r for r in rows if r[2] > 0], key=lambda r: -r[2])[:3]
    negatives = sorted([r for r in rows if r[1] is None or r[1] < 1], key=lambda r: -(r[3] - r[2]))[:2]
    reasons = [Reason(a.field, "+", round(p, 2), detail(a, m), sources.get(a.field)) for a, m, p, _ in positives]
    reasons += [Reason(a.field, "-", round(mx - p, 2), detail(a, m), sources.get(a.field)) for a, m, p, mx in negatives]

    return ScoreResult(fit, rule_score, semantic_score, tier, completeness, needs_research, reasons)
