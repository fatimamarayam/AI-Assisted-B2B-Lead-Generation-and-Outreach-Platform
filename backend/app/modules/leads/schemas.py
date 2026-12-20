from pydantic import BaseModel, ConfigDict, Field


class LeadIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    website: str | None = None
    industry: str | None = None
    country: str | None = None
    city: str | None = None
    employees: int | None = Field(default=None, ge=0)
    revenue_usd: int | None = Field(default=None, ge=0)
    ownership: str | None = None
    region: str | None = None
    beds: int | None = Field(default=None, ge=0)
    budget_usd: int | None = Field(default=None, ge=0)
    tech_signals: list[str] = []
    description: str = ""


class LeadOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    domain: str | None
    industry: str | None
    country: str | None
    city: str | None
    employees: int | None
    revenue_usd: int | None
    ownership: str | None
    region: str | None = None
    beds: int | None = None
    budget_usd: int | None = None
    tech_signals: list[str]
    origin: str
    status: str
    completeness: float
    best_email: str | None = None  # best contact for outreach (Apollo-style email column, 20 Dec)
    best_email_status: str | None = None


class ReasonOut(BaseModel):
    attribute: str
    direction: str
    points: float
    detail: str
    source_url: str | None


class ScoreOut(BaseModel):
    lead_id: str
    icp_id: str
    icp_version: int
    fit_score: float
    rule_score: float
    semantic_score: float | None
    tier: str
    completeness: float
    needs_research: bool
    reasons: list[ReasonOut]


class ImportPreviewOut(BaseModel):
    import_id: str
    filename: str
    total_rows: int
    columns: list[str]
    suggested_mapping: dict[str, str | None]
    preview: list[dict]


class ImportCommitIn(BaseModel):
    mapping: dict[str, str | None]  # file column -> platform field (or null to ignore)


class PossibleDuplicate(BaseModel):
    row_name: str
    existing_id: str
    existing_name: str
    similarity: float


class ImportResultOut(BaseModel):
    created: int
    merged: int
    skipped: int
    possible_duplicates: list[PossibleDuplicate]
