from sqlalchemy import JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TenantMixin, new_id


class BusinessProfile(Base, TenantMixin):
    """The seller's own company (M02). One per workspace."""

    __tablename__ = "business_profile"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_name: Mapped[str] = mapped_column(String(200), default="")
    website: Mapped[str] = mapped_column(String(200), default="")
    industry: Mapped[str] = mapped_column(String(100), default="")
    headquarters: Mapped[str] = mapped_column(String(120), default="")
    services: Mapped[list] = mapped_column(JSON, default=list)
    value_proposition: Mapped[str] = mapped_column(Text, default="")
    differentiators: Mapped[list] = mapped_column(JSON, default=list)
    proof_points: Mapped[list] = mapped_column(JSON, default=list)  # [{title, industry, result}] max 10
    tone: Mapped[str] = mapped_column(String(20), default="consultative")  # formal | friendly | consultative
    max_words: Mapped[int] = mapped_column(default=150)
    sender_name: Mapped[str] = mapped_column(String(120), default="")
    signature: Mapped[str] = mapped_column(Text, default="")
