"""Normalized (3NF) OLTP database models under the `oltp` PostgreSQL schema.

Design highlights:
- Surrogate integer primary keys for fast joins and stable foreign keys.
- Natural deduplication key `(source_name, external_id)` on `job_postings`
  to guarantee idempotent ingestion runs.
- Nullable `embedding` vector columns (384 dims) ready for Phase 5 (ML/DL)
  without introducing ML dependencies in earlier phases.
"""

from datetime import datetime
from enum import StrEnum
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

OLTP_SCHEMA = "oltp"
EMBEDDING_DIM = 384


class WorkModality(StrEnum):
    """Normalized work arrangement values."""

    REMOTE = "remote"
    HYBRID = "hybrid"
    ONSITE = "onsite"
    UNKNOWN = "unknown"


class SeniorityLevel(StrEnum):
    """Normalized seniority buckets."""

    INTERN = "intern"
    JUNIOR = "junior"
    MID = "mid"
    SENIOR = "senior"
    LEAD = "lead"
    UNKNOWN = "unknown"


class ApplicationStatus(StrEnum):
    """Lifecycle states for tracked job applications (also used as ML feedback labels)."""

    SAVED = "saved"
    APPLIED = "applied"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"
    DISMISSED = "dismissed"


class Company(Base):
    """Normalized hiring organization entity."""

    __tablename__ = "companies"
    __table_args__ = ({"schema": OLTP_SCHEMA},)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(255), nullable=False, unique=True, index=True)
    industry: Mapped[str | None] = mapped_column(String(150), nullable=True)
    website_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    job_postings: Mapped[list["JobPosting"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )


class SearchProfile(Base):
    """User-defined search parameters and candidate context (resume / preferences)."""

    __tablename__ = "search_profiles"
    __table_args__ = (
        CheckConstraint(
            "min_salary IS NULL OR min_salary >= 0",
            name="search_profiles_min_salary_non_negative",
        ),
        {"schema": OLTP_SCHEMA},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    target_role: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    work_modality: Mapped[str | None] = mapped_column(String(30), nullable=True)
    min_salary: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    salary_currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    keywords: Mapped[list[str]] = mapped_column(JSONB, default=list, nullable=False)
    resume_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    resume_embedding: Mapped[list[float] | None] = mapped_column(
        Vector(EMBEDDING_DIM), nullable=True
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    applications: Mapped[list["Application"]] = relationship(
        back_populates="search_profile", cascade="all, delete-orphan"
    )


class JobPosting(Base):
    """Normalized job offer ingested from an external source or seed dataset."""

    __tablename__ = "job_postings"
    __table_args__ = (
        UniqueConstraint(
            "source_name", "external_id", name="uq_job_postings_source_external_id"
        ),
        CheckConstraint(
            "salary_min IS NULL OR salary_min >= 0",
            name="job_postings_salary_min_non_negative",
        ),
        CheckConstraint(
            "salary_max IS NULL OR salary_max >= 0",
            name="job_postings_salary_max_non_negative",
        ),
        CheckConstraint(
            "salary_min IS NULL OR salary_max IS NULL OR salary_max >= salary_min",
            name="job_postings_salary_range_valid",
        ),
        Index("ix_job_postings_posted_at", "posted_at"),
        Index("ix_job_postings_modality_seniority", "work_modality", "seniority_level"),
        {"schema": OLTP_SCHEMA},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(f"{OLTP_SCHEMA}.companies.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    source_name: Mapped[str] = mapped_column(String(80), nullable=False)
    external_id: Mapped[str] = mapped_column(String(255), nullable=False)

    title: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    country: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    work_modality: Mapped[str] = mapped_column(
        String(30), default=WorkModality.UNKNOWN.value, nullable=False
    )
    seniority_level: Mapped[str] = mapped_column(
        String(30), default=SeniorityLevel.UNKNOWN.value, nullable=False
    )

    salary_min: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    salary_max: Mapped[float | None] = mapped_column(Numeric(12, 2), nullable=True)
    salary_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)

    url: Mapped[str] = mapped_column(String(1000), nullable=False)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # Retain raw source payload for traceability and safe reprocessing
    raw_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)

    # Reserved for Phase 5 semantic search & matching
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)

    company: Mapped["Company"] = relationship(back_populates="job_postings")
    skill_links: Mapped[list["JobPostingSkill"]] = relationship(
        back_populates="job_posting", cascade="all, delete-orphan"
    )
    applications: Mapped[list["Application"]] = relationship(
        back_populates="job_posting", cascade="all, delete-orphan"
    )


class Skill(Base):
    """Canonical skill catalog (languages, frameworks, databases, BI, ML/DL tools)."""

    __tablename__ = "skills"
    __table_args__ = ({"schema": OLTP_SCHEMA},)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, unique=True, index=True)
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)

    job_links: Mapped[list["JobPostingSkill"]] = relationship(
        back_populates="skill", cascade="all, delete-orphan"
    )


class JobPostingSkill(Base):
    """Many-to-many associative table linking job postings to extracted skills."""

    __tablename__ = "job_posting_skills"
    __table_args__ = (
        CheckConstraint(
            "confidence >= 0.0 AND confidence <= 1.0",
            name="job_posting_skills_confidence_range",
        ),
        {"schema": OLTP_SCHEMA},
    )

    job_posting_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(f"{OLTP_SCHEMA}.job_postings.id", ondelete="CASCADE"),
        primary_key=True,
    )
    skill_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(f"{OLTP_SCHEMA}.skills.id", ondelete="CASCADE"),
        primary_key=True,
    )
    is_required: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)

    job_posting: Mapped["JobPosting"] = relationship(back_populates="skill_links")
    skill: Mapped["Skill"] = relationship(back_populates="job_links")


class Application(Base):
    """Tracks user actions and application pipeline state for a given job posting."""

    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint(
            "search_profile_id",
            "job_posting_id",
            name="uq_applications_profile_job",
        ),
        {"schema": OLTP_SCHEMA},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    search_profile_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(f"{OLTP_SCHEMA}.search_profiles.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    job_posting_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey(f"{OLTP_SCHEMA}.job_postings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(
        String(30), default=ApplicationStatus.SAVED.value, nullable=False, index=True
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    search_profile: Mapped["SearchProfile"] = relationship(back_populates="applications")
    job_posting: Mapped["JobPosting"] = relationship(back_populates="applications")
