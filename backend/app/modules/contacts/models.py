from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TenantMixin, new_id


class Contact(Base, TenantMixin):
    """A person (or a shared mailbox such as info@) at a lead company, with a verified email (Hunter-style)."""

    __tablename__ = "contact"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("company.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(200), default="")
    title: Mapped[str] = mapped_column(String(200), default="")
    email: Mapped[str] = mapped_column(String(254), default="")
    email_type: Mapped[str] = mapped_column(String(20), default="personal")  # personal | generic
    email_status: Mapped[str] = mapped_column(String(20), default="unverified")
    # valid | accept_all | invalid | disposable | webmail | unknown | unverified
    confidence: Mapped[int] = mapped_column(Integer, default=0)  # 0..100
    source_url: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[str] = mapped_column(String(20), default="user")  # user | website | pattern
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
