from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class AttributeIn(BaseModel):
    field: str
    kind: Literal["categorical", "range", "location", "set"]
    weight: float = Field(ge=0, le=10)  # FR-M03-02
    label: str = ""
    values: list[str] = []
    related: list[str] = []
    countries: list[str] = []
    min: float | None = None
    max: float | None = None


class ExclusionIn(BaseModel):
    field: str
    op: Literal["eq", "in", "lt", "gt"]
    value: Any
    text: str = ""


class IcpIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    is_default: bool = False
    attributes: list[AttributeIn] = Field(min_length=1)
    exclusions: list[ExclusionIn] = []
    needs_text: str = ""


class IcpOut(IcpIn):
    model_config = ConfigDict(from_attributes=True)
    id: str
    version: int
