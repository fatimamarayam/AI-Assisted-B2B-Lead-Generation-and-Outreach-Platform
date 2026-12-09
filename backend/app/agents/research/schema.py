"""Structured output the LLM must return (validated by Pydantic before saving)."""
from typing import Literal

from pydantic import BaseModel, Field

PROFILE_FIELDS = Literal[
    "description", "industry", "sub_industry", "country", "city", "locations_count", "employees",
    "revenue_usd", "ownership", "founded_year", "key_services", "tech_signal", "decision_maker",
    "generic_contact", "need_signal", "trigger_event",
]


class ExtractedFact(BaseModel):
    field: PROFILE_FIELDS
    value: str = Field(description="The fact, short. For decision_maker use 'Name - Role'.")
    quote: str = Field(description="Exact sentence copied from the source text that proves the fact.")
    source_url: str = Field(description="URL of the source the quote comes from.")
    event_type: str | None = Field(default=None, description="For trigger_event only: expansion, new_facility, "
                                   "hiring, funding, leadership_change, digital_initiative, accreditation")


class Extraction(BaseModel):
    facts: list[ExtractedFact] = []
