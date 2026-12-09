from pydantic import BaseModel, Field


class Need(BaseModel):
    need: str = Field(description="A likely business need of the prospect, one short sentence.")
    evidence_fact_id: str = Field(description="id of the fact that supports this need.")
    matching_service: str = Field(description="Which of the seller's services addresses it.")


class Needs(BaseModel):
    needs: list[Need] = Field(default_factory=list, max_length=2)


class Draft(BaseModel):
    subject: str = Field(description="Max 8 words.")
    body: str = Field(description="Plain text email body, max 150 words, no signature.")
    facts_used: list[str] = Field(default_factory=list, description="ids of the facts mentioned in the email.")
