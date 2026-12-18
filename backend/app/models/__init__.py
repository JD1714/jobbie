"""SQLAlchemy ORM models package."""

from app.models.dw import (
    BridgeJobSkill,
    DimCompany,
    DimDate,
    DimLocation,
    DimRole,
    DimSkill,
    FactJobPosting,
)
from app.models.oltp import (
    Application,
    ApplicationStatus,
    Company,
    JobPosting,
    JobPostingSkill,
    SearchProfile,
    SeniorityLevel,
    Skill,
    WorkModality,
)

__all__ = [
    "Application",
    "ApplicationStatus",
    "BridgeJobSkill",
    "Company",
    "DimCompany",
    "DimDate",
    "DimLocation",
    "DimRole",
    "DimSkill",
    "FactJobPosting",
    "JobPosting",
    "JobPostingSkill",
    "SearchProfile",
    "SeniorityLevel",
    "Skill",
    "WorkModality",
]
