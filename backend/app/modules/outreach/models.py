from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TenantMixin, new_id


class EmailDraft(Base, TenantMixin):
    """An outreach email for one lead, with every version kept (FR-M07-08)."""

    __tablename__ = "email_draft"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("company.id", ondelete="CASCADE"), index=True)
    campaign_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=0)
    subject: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    tone: Mapped[str] = mapped_column(String(20), default="consultative")
    needs: Mapped[list] = mapped_column(JSON, default=list)
    facts_used: Mapped[list] = mapped_column(JSON, default=list)
    unsupported: Mapped[list] = mapped_column(JSON, default=list)
    # Generating | NeedsFix | ReadyForReview | Approved | Rejected | Sent | Failed
    status: Mapped[str] = mapped_column(String(20), default="Generating")
    approved_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reject_reason: Mapped[str] = mapped_column(Text, default="")
    prompt_version: Mapped[str] = mapped_column(String(30), default="")
    history: Mapped[list] = mapped_column(JSON, default=list)  # [{version, subject, body, author, at}]
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
