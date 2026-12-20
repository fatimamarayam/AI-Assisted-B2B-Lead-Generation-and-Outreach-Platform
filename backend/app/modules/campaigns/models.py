from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TenantMixin, new_id


class Campaign(Base, TenantMixin):
    __tablename__ = "campaign"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200))
    icp_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="Active")  # Active | Paused | Archived
    # Sequence (Hunter/Lemlist style): days after the previous email for each automatic follow-up draft
    followup_days: Mapped[list | None] = mapped_column(JSON, nullable=True)  # e.g. [3, 7]; None = workspace default
    # Sending window in the prospect's time zone; None = any time
    send_days: Mapped[list | None] = mapped_column(JSON, nullable=True)  # 0=Mon .. 6=Sun
    send_start_hour: Mapped[int | None] = mapped_column(Integer, nullable=True)
    send_end_hour: Mapped[int | None] = mapped_column(Integer, nullable=True)
    timezone: Mapped[str | None] = mapped_column(String(60), nullable=True)


class CampaignLead(Base, TenantMixin):
    __tablename__ = "campaign_lead"
    __table_args__ = (UniqueConstraint("campaign_id", "company_id", name="uq_campaign_lead"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    campaign_id: Mapped[str] = mapped_column(ForeignKey("campaign.id", ondelete="CASCADE"), index=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("company.id", ondelete="CASCADE"), index=True)


class MailSettings(Base, TenantMixin):
    """SMTP settings per workspace (FR-M08-02). Password stored encrypted."""

    __tablename__ = "mail_settings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    host: Mapped[str] = mapped_column(String(200))
    port: Mapped[int] = mapped_column(Integer, default=587)
    username: Mapped[str] = mapped_column(String(200), default="")
    password_enc: Mapped[str] = mapped_column(Text, default="")
    use_tls: Mapped[bool] = mapped_column(Boolean, default=True)
    sender_name: Mapped[str] = mapped_column(String(120))
    sender_email: Mapped[str] = mapped_column(String(254))
    company_address: Mapped[str] = mapped_column(Text, default="")
    daily_limit: Mapped[int] = mapped_column(Integer, default=50)
    # Reading replies (IMAP, Sprint 5.8): empty username/password means "same login as SMTP".
    imap_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    imap_host: Mapped[str] = mapped_column(String(200), default="")
    imap_port: Mapped[int] = mapped_column(Integer, default=993)
    imap_username: Mapped[str] = mapped_column(String(200), default="")
    imap_password_enc: Mapped[str] = mapped_column(Text, default="")
    imap_last_uid: Mapped[int] = mapped_column(Integer, default=0)
    imap_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    imap_error: Mapped[str | None] = mapped_column(Text, nullable=True)


class Message(Base, TenantMixin):
    """One email, outgoing or incoming (FR-M08-04)."""

    __tablename__ = "message"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("company.id", ondelete="CASCADE"), index=True)
    draft_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    campaign_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    direction: Mapped[str] = mapped_column(String(3), default="out")  # out | in
    to_email: Mapped[str] = mapped_column(String(254), default="")
    subject: Mapped[str] = mapped_column(Text, default="")
    body: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="Queued")  # Queued | Sending | Sent | Failed | Blocked | Bounced
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    smtp_message_id: Mapped[str | None] = mapped_column(String(300), nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(80), unique=True)


class OptOut(Base, TenantMixin):
    __tablename__ = "opt_out"
    __table_args__ = (UniqueConstraint("workspace_id", "email_or_domain", name="uq_opt_out"),)
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    email_or_domain: Mapped[str] = mapped_column(String(254))
    reason: Mapped[str] = mapped_column(String(200), default="")


class FollowUp(Base, TenantMixin):
    __tablename__ = "follow_up"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    company_id: Mapped[str] = mapped_column(ForeignKey("company.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[str] = mapped_column(String(36))
    step: Mapped[int] = mapped_column(Integer, default=1)
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="Open")  # Open | Done | Cancelled
