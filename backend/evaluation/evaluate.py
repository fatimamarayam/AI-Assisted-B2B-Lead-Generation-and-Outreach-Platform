"""Agent evaluation against the manual research baseline (SRS NFR-ACC-01/02, supervisor direction 30 Nov).

Usage (from backend/, with Ollama running):
    python -m evaluation.evaluate ../ICP_Company_Data_Sheet.xlsx --limit 10 --out eval_results.xlsx

The baseline is the manual sheet ("Data Entry" tab: Company Name, Website, Industry / Category, Country,
City, Company Size, Revenue, C-Level Contact Name, ...). For each company the research agent runs on the
name + website only, and its facts are compared field by field with what the team found by hand.

precision = correct / fields the agent filled        (how often the agent is right when it answers)
recall    = correct / fields the manual sheet filled (how much of the manual work the agent reproduces)
"""
from __future__ import annotations

import argparse
import re
import time
from dataclasses import dataclass, field

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill

from app.modules.leads.importer import to_int

FIELDS = ["industry", "country", "city", "employees", "decision_maker"]
COLUMNS = {"name": "Company Name", "website": "Website", "industry": "Industry / Category", "country": "Country",
           "city": "City", "employees": "Company Size (employees)", "decision_maker": "C-Level Contact Name"}
COUNTRY_ALIASES = {"uae": "united arab emirates", "u.a.e": "united arab emirates", "emirates": "united arab emirates",
                   "ksa": "saudi arabia", "pk": "pakistan"}


def _words(s: str) -> set[str]:
    """Lower-case words, 'health care' = 'healthcare', simple plurals removed ('hospitals' = 'hospital')."""
    s = re.sub(r"health\s*-?\s*care", "healthcare", s.lower())
    return {w[:-1] if len(w) > 4 and w.endswith("s") and not w.endswith("ss") else w for w in re.findall(r"[a-z0-9]+", s)}


def _country(s: str) -> str:
    s = s.strip().lower()
    return COUNTRY_ALIASES.get(s, s)


def match(field_name: str, manual: str, agent: str) -> bool:
    """Is the agent's value consistent with the manual value?"""
    if not manual or not agent:
        return False
    m, a = str(manual).strip(), str(agent).strip()
    if field_name == "country":
        return _country(m) == _country(a) or _country(a) in _country(m)
    if field_name == "city":
        cities = [c.strip().lower() for c in re.split(r"[/,;]| and ", m) if c.strip()]
        return any(c and (c in a.lower() or a.lower() in c) for c in cities)
    if field_name == "industry":
        return bool(_words(a) & (_words(m) - {"and", "group", "network"}))
    if field_name == "employees":
        mi, ai = to_int(m.split("(")[0]), to_int(a.split("(")[0])  # "8,000+ (incl. 1,600 doctors)" -> 8000
        return bool(mi and ai and abs(mi - ai) <= 0.3 * mi)
    if field_name == "decision_maker":
        a_name = a.split(" - ")[0]
        surname = [w for w in re.findall(r"[a-z]+", m.lower()) if w not in {"dr", "mr", "ms", "mrs", "prof"}]
        return bool(surname) and surname[-1] in a_name.lower()
    return m.lower() == a.lower()


@dataclass
class FieldScore:
    manual: int = 0
    agent: int = 0
    correct: int = 0
    both: int = 0  # agent filled AND the manual sheet has a value to check it against

    @property
    def checked_precision(self) -> float:
        """Precision over values that can be checked: an 'extra' value (manual cell empty) is not counted
        as wrong here, because nobody verified it (evaluation #3: 7 such extras)."""
        return self.correct / self.both if self.both else 0.0

    @property
    def precision(self) -> float:
        return self.correct / self.agent if self.agent else 0.0

    @property
    def recall(self) -> float:
        return self.correct / self.manual if self.manual else 0.0


@dataclass
class Report:
    rows: list[dict] = field(default_factory=list)
    scores: dict[str, FieldScore] = field(default_factory=lambda: {f: FieldScore() for f in FIELDS})
    durations: list[float] = field(default_factory=list)

    def overall(self) -> FieldScore:
        t = FieldScore()
        for s in self.scores.values():
            t.manual += s.manual
            t.agent += s.agent
            t.correct += s.correct
            t.both += s.both
        return t


def read_baseline(path: str, limit: int | None = None) -> list[dict]:
    ws = load_workbook(path, data_only=True)["Data Entry"]
    rows = list(ws.iter_rows(values_only=True))
    header = [str(h or "").strip() for h in rows[0]]
    idx = {k: header.index(v) for k, v in COLUMNS.items() if v in header}
    out = []
    for r in rows[1:]:
        name = r[idx["name"]] if r and idx.get("name") is not None else None
        if not name:
            continue
        out.append({k: ("" if r[i] is None else str(r[i]).strip()) for k, i in idx.items()})
        if limit and len(out) >= limit:
            break
    return out


def agent_values(facts: list[dict]) -> dict[str, str]:
    vals: dict[str, str] = {}
    for f in facts:
        if f["field"] in FIELDS and f["field"] not in vals:
            vals[f["field"]] = f["value"]
    return vals


def evaluate(baseline: list[dict], research, log=print) -> Report:
    """research(name, website) -> (facts, duration_seconds, log_lines)."""
    rep = Report()
    for i, b in enumerate(baseline, 1):
        domain = re.sub(r"^https?://(www\.)?", "", b.get("website", "")).split("/")[0] or None
        facts, secs, lines = research(b["name"], domain)
        rep.durations.append(secs)
        got = agent_values(facts)
        row = {"company": b["name"], "seconds": round(secs, 1), "facts": len(facts)}
        for f in FIELDS:
            s = rep.scores[f]
            m, a = b.get(f, ""), got.get(f, "")
            ok = match(f, m, a)
            s.manual += bool(m)
            s.agent += bool(a)
            s.correct += ok
            s.both += bool(m and a)
            row[f"{f} (manual)"], row[f"{f} (agent)"] = m, a
            row[f"{f} result"] = "correct" if ok else ("missed" if m and not a else
                                                       "different" if m and a else "extra" if a else "")
        rep.rows.append(row)
        log(f"[{i}/{len(baseline)}] {b['name']}: {len(facts)} facts in {secs:.0f}s")
    return rep


def write_report(rep: Report, path: str) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws.append(["Field", "Manual filled", "Agent filled", "Both filled", "Correct", "Precision",
               "Precision (checkable only)", "Recall"])
    for f, s in list(rep.scores.items()) + [("ALL FIELDS", rep.overall())]:
        ws.append([f, s.manual, s.agent, s.both, s.correct, round(s.precision, 3),
                   round(s.checked_precision, 3), round(s.recall, 3)])
    ws.append([])
    if rep.durations:
        ws.append(["Companies", len(rep.durations)])
        ws.append(["Average seconds per company", round(sum(rep.durations) / len(rep.durations), 1)])
    ws.append(["Targets (SRS)", "precision >= 0.80 (NFR-ACC-01), recall >= 0.70 (NFR-ACC-02)"])
    for c in ws[1]:
        c.font = Font(bold=True)
    d = wb.create_sheet("Per company")
    if rep.rows:
        d.append(list(rep.rows[0].keys()))
        colors = {"correct": "C6EFCE", "different": "FFC7CE", "missed": "FFEB9C", "extra": "DDEBF7"}
        for r in rep.rows:
            d.append(list(r.values()))
            for cell in d[d.max_row]:
                if cell.value in colors:
                    cell.fill = PatternFill("solid", fgColor=colors[cell.value])
        for c in d[1]:
            c.font = Font(bold=True)
    wb.save(path)


def real_research(icp_hints):
    from app.agents.research.graph import default_tools, run_research

    tools = default_tools()

    def run(name, domain):
        t = time.monotonic()
        try:
            r = run_research(name, domain, tools, icp_hints)
            return r.get("facts", []), time.monotonic() - t, r.get("log", [])
        except Exception as e:  # one failure never stops the evaluation
            return [], time.monotonic() - t, [f"error: {e}"]
    return run


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("baseline", help="manual research .xlsx (Data Entry tab)")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--out", default="eval_results.xlsx")
    a = p.parse_args()

    from app.agents.research.graph import hints_from_icp
    from app.modules.scoring.templates import ICP_TEMPLATES

    class _Icp:  # the template ICP, without needing a database
        attributes = ICP_TEMPLATES["uae-healthcare"]["attributes"]

    baseline = read_baseline(a.baseline, a.limit)
    rep = evaluate(baseline, real_research(hints_from_icp(_Icp)))
    write_report(rep, a.out)
    o = rep.overall()
    print(f"\nPrecision {o.precision:.0%}  Recall {o.recall:.0%}  ->  {a.out}")


if __name__ == "__main__":
    main()
