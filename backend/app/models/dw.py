"""Dimensional Star Schema models under the `dw` PostgreSQL schema (Kimball methodology).

Grain of `dw.fact_job_postings`:
    One row per unique job posting (sourced from `oltp.job_postings`).

Many-to-many skill relationship:
    Handled via `dw.bridge_job_skill` -> `dw.dim_skill` to prevent fan-out
    (double counting) when aggregating posting counts or salary metrics.
"""

from datetime import date, datetime

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

DW_SCHEMA = "dw"


class DimDate(Base):
    """Calendar dimension at daily grain (`date_key` = YYYYMMDD)."""

    __tablename__ = "dim_date"
    __table_args__ = ({"schema": DW_SCHEMA},)

    date_key: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_date: Mapped[date] = mapped_column(Date, nullable=False, unique=True, index=True)
    year: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    quarter: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    month_name: Mapped[str] = mapped_column(String(20), nullable=False)
    week_of_year: Mapped[int] = mapped_column(Integer, nullable=False)
    day_of_week: Mapped[str] = mapped_column(String(20), nullable=False)
    is_weekend: Mapped[bool] = mapped_column(Boolean, nullable=False)


class DimCompany(Base):
    """Company dimension (industry denormalized here to preserve Star Schema simplicity)."""

    __tablename__ = "dim_company"
    __table_args__ = ({"schema": DW_SCHEMA},)

    company_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_company_id: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, index=True)
    company_name: Mapped[str] = mapped_column(String(255), nullable=False)
    industry: Mapped[str] = mapped_column(String(150), nullable=False, default="Unknown", index=True)
    website_url: Mapped[str | None] = mapped_column(String(500), nullable=True)


class DimLocation(Base):
    """Geographic and remote-region dimension."""

    __tablename__ = "dim_location"
    __table_args__ = (
        UniqueConstraint("location_name", "country", name="uq_dim_location_name_country"),
        {"schema": DW_SCHEMA},
    )

    location_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    location_name: Mapped[str] = mapped_column(String(200), nullable=False)
    country: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    is_remote: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)


class DimRole(Base):
    """Role profile dimension combining role family, seniority, and work modality."""

    __tablename__ = "dim_role"
    __table_args__ = (
        UniqueConstraint(
            "role_family",
            "seniority_level",
            "work_modality",
            name="uq_dim_role_family_seniority_modality",
        ),
        {"schema": DW_SCHEMA},
    )

    role_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    role_family: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    seniority_level: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    work_modality: Mapped[str] = mapped_column(String(30), nullable=False, index=True)


class DimSkill(Base):
    """Canonical skill dimension for technology demand and skill-gap analysis."""

    __tablename__ = "dim_skill"
    __table_args__ = ({"schema": DW_SCHEMA},)

    skill_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_skill_id: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, index=True)
    skill_name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)


class FactJobPosting(Base):
    """Central fact table (grain: 1 row per unique job posting)."""

    __tablename__ = "fact_job_postings"
    __table_args__ = ({"schema": DW_SCHEMA},)

    job_posting_key: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_job_posting_id: Mapped[int] = mapped_column(
        Integer, nullable=False, unique=True, index=True
    )

    # Dimension foreign keys
    date_key: Mapped[int] = mapped_column(
        Integer, ForeignKey(f"{DW_SCHEMA}.dim_date.date_key"), nullable=False, index=True
    )
    company_key: Mapped[int] = mapped_column(
        Integer, ForeignKey(f"{DW_SCHEMA}.dim_company.company_key"), nullable=False, index=True
    )
    location_key: Mapped[int] = mapped_column(
        Integer, ForeignKey(f"{DW_SCHEMA}.dim_location.location_key"), nullable=False, index=True
    )
    role_key: Mapped[int] = mapped_column(
        Integer, ForeignKey(f"{DW_SCHEMA}.dim_role.role_key"), nullable=False, index=True
    )

    # Degenerate dimensions (attributes kept on the fact for drill-down)
    source_name: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    job_title: Mapped[str] = mapped_column(String(300), nullable=False)
    salary_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # Additive / semi-additive numeric measures (facts)
    salary_min: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    salary_max: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    salary_mid: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    has_salary: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    skill_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    posting_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    loaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    dim_date: Mapped["DimDate"] = relationship()
    dim_company: Mapped["DimCompany"] = relationship()
    dim_location: Mapped["DimLocation"] = relationship()
    dim_role: Mapped["DimRole"] = relationship()
    skill_bridges: Mapped[list["BridgeJobSkill"]] = relationship(
        back_populates="fact_job_posting", cascade="all, delete-orphan"
    )


class BridgeJobSkill(Base):
    """Bridge table resolving the N:M relationship between job postings and skills."""

    __tablename__ = "bridge_job_skill"
    __table_args__ = ({"schema": DW_SCHEMA},)

    job_posting_key: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(f"{DW_SCHEMA}.fact_job_postings.job_posting_key", ondelete="CASCADE"),
        primary_key=True,
    )
    skill_key: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(f"{DW_SCHEMA}.dim_skill.skill_key", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    )
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)

    fact_job_posting: Mapped["FactJobPosting"] = relationship(back_populates="skill_bridges")
    dim_skill: Mapped["DimSkill"] = relationship()
