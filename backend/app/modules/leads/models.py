from sqlalchemy import JSON, BigInteger, Float, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, TenantMixin, new_id


class Company(Base, TenantMixin):
    __tablename__ = "company"
    __table_args__ = (UniqueConstraint("workspace_id", "domain", name="uq_company_domain"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(200))
    domain: Mapped[str | None] = mapped_column(String(200), nullable=True)
    industry: Mapped[str | None] = mapped_column(String(100), nullable=True)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True)
    city: Mapped[str | None] = mapped_column(String(80), nullable=True)
    employees: Mapped[int | None] = mapped_column(Integer, nullable=True)
    revenue_usd: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    ownership: Mapped[str | None] = mapped_column(String(40), nullable=True)
    region: Mapped[str | None] = mapped_column(String(80), nullable=True)  # emirate / state / region
    beds: Mapped[int | None] = mapped_column(Integer, nullable=True)  # hospital size (healthcare ICPs)
    budget_usd: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # estimated yearly IT budget
    tech_signals: Mapped[list] = mapped_column(JSON, default=list)
    description: Mapped[str] = mapped_column(Text, default="")
    origin: Mapped[str] = mapped_column(String(20), default="Manual")  # Imported | Discovered | Manual
    status: Mapped[str] = mapped_column(String(20), default="New")
    completeness: Mapped[float] = mapped_column(Float, default=0.0)
    # Columns the research agent filled (so a new run may replace them; user values are never touched).
    # None = researched before Sprint 4.9, when this was not recorded (D-25).
    agent_fields: Mapped[list | None] = mapped_column(JSON, nullable=True, default=list)


class ImportSession(Base, TenantMixin):
    """Holds an uploaded file's rows between preview and commit (FR-M04-01)."""

    __tablename__ = "import_session"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    filename: Mapped[str] = mapped_column(String(255))
    columns: Mapped[list] = mapped_column(JSON, default=list)
    rows: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="Preview")  # Preview | Committed
