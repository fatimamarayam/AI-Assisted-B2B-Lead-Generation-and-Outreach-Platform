"""CSV / Excel import with column mapping and de-duplication (FR-M04-01..04, SDD 4.4)."""
import csv
import io
import re
from datetime import date

from openpyxl import load_workbook
from rapidfuzz import fuzz

from app.core.errors import AppError

MAX_ROWS = 1000
FIELDS = ["name", "website", "industry", "country", "city", "employees", "revenue_usd", "ownership", "region", "beds", "budget_usd", "description"]

# Header words that suggest a platform field (used to pre-fill the mapping dropdowns).
_HINTS = {
    "name": ["company", "company name", "name", "organisation", "organization", "account"],
    "website": ["website", "url", "domain", "web", "site"],
    "industry": ["industry", "sector", "category", "industry / category"],
    "country": ["country"],
    "city": ["city", "emirate", "location"],
    "employees": ["employees", "size", "company size", "headcount", "staff"],
    "revenue_usd": ["revenue", "turnover", "annual revenue"],
    "region": ["region", "state", "province"],
    "beds": ["beds", "bed count", "bed capacity", "number of beds"],
    "budget_usd": ["budget", "it budget", "tech budget", "budget usd"],
    "ownership": ["ownership", "owner type"],
    "description": ["description", "about", "notes", "business needs"],
}
_SUFFIXES = r"\b(llc|l\.l\.c|fz-llc|fzco|fze|pjsc|ltd|limited|inc|co|company|group|hospital group|healthcare)\b"


def parse_file(filename: str, content: bytes) -> tuple[list[str], list[dict]]:
    name = filename.lower()
    if name.endswith(".csv"):
        text = content.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        columns = [c.strip() for c in (reader.fieldnames or []) if c and c.strip()]
        rows = [{(k or "").strip(): (v or "").strip() for k, v in r.items() if k} for r in reader]
    elif name.endswith(".xlsx"):
        ws = load_workbook(io.BytesIO(content), read_only=True, data_only=True).active
        it = ws.iter_rows(values_only=True)
        header = next(it, None) or []
        columns = [str(h).strip() for h in header if h is not None and str(h).strip()]
        rows = []
        for r in it:
            row = {str(h).strip(): ("" if v is None else str(v).strip()) for h, v in zip(header, r) if h is not None}
            if any(row.values()):
                rows.append(row)
    else:
        raise AppError(400, "UNSUPPORTED_FILE", "Only .csv and .xlsx files can be imported.")
    if not columns:
        raise AppError(400, "EMPTY_FILE", "The file has no header row.")
    if len(rows) > MAX_ROWS:
        raise AppError(400, "TOO_MANY_ROWS", f"The file has {len(rows)} rows; the limit is {MAX_ROWS}.",
                       "Split the file into smaller parts.")
    return columns, rows


def guess_mapping(columns: list[str]) -> dict[str, str | None]:
    mapping: dict[str, str | None] = {}
    used: set[str] = set()
    for col in columns:
        c = col.strip().lower()
        match = None
        for field, hints in _HINTS.items():
            if field not in used and c in hints:
                match = field
                break
        mapping[col] = match
        if match:
            used.add(match)
    return mapping


def normalise_name(name: str) -> str:
    s = re.sub(_SUFFIXES, " ", name.lower())
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", s).split())


def similar(a: str, b: str) -> float:
    return fuzz.token_set_ratio(normalise_name(a), normalise_name(b))


def to_int(value: str) -> int | None:
    """Accept '1,200', '1200', '200-500' (takes the midpoint), '$90M', '791 (as of June 2026)'."""
    if not value:
        return None
    s = value.lower().replace(",", "").replace("$", "").replace("usd", "").strip()
    # Dates are not part of the number: drop '(…)' notes and 'as of / in / since <year>' (D-20).
    s = re.sub(r"\([^)]*\)", " ", s)
    this_year = date.today().year

    def _year(m: re.Match) -> str:  # only real past/current years ('2047 to 2132' are staff counts)
        return " " if 1900 <= int(m.group(2)) <= this_year + 1 else m.group(0)
    s = re.sub(r"\b(as of|as at|in|since|by|from|until|updated)\b[^0-9]*\b((?:19|20)\d\d)\b", _year, s).strip()
    mult = 1
    unit = re.search(r"\d\s*(k|thousand|m|mn|million|b|bn|billion)\b", s)
    if unit:
        mult = {"k": 1_000, "thousand": 1_000, "b": 1_000_000_000, "bn": 1_000_000_000,
                "billion": 1_000_000_000}.get(unit.group(1), 1_000_000)
    rng = re.fullmatch(r"\D*(\d+(?:\.\d+)?)\s*[a-z]*\s*(?:-|–|to)\s*(\d+(?:\.\d+)?)\D*", s)
    if rng:  # only an explicit range ('200-500', '200 to 500') takes the midpoint
        return int((float(rng.group(1)) + float(rng.group(2))) / 2 * mult)
    nums = re.findall(r"\d+(?:\.\d+)?", s)
    if not nums:
        return None
    return int(float(nums[0]) * mult)


def map_row(row: dict, mapping: dict[str, str | None]) -> dict:
    out: dict = {}
    for col, field in mapping.items():
        if not field or field not in FIELDS:
            continue
        val = row.get(col, "")
        if field in ("employees", "revenue_usd", "beds", "budget_usd"):
            out[field] = to_int(val)
        elif val:
            out[field] = val
    return out
