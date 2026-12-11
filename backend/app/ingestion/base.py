"""Adapter contract (`JobSource`), normalized DTO (`NormalizedJob`), and cleaning helpers."""

import html
import re
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field

from app.models.oltp import SeniorityLevel, WorkModality

_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WHITESPACE_RE = re.compile(r"\s+")
_SALARY_NUMBER_RE = re.compile(r"\$?\s*([0-9]{2,3}(?:[,\.][0-9]{3})+|[0-9]{2,3})\s*([kK])?")


class NormalizedJob(BaseModel):
    """Provider-agnostic representation of a single job posting."""

    source_name: str
    external_id: str
    company_name: str
    company_industry: str | None = None
    company_website: str | None = None

    title: str
    description: str
    location: str | None = None
    country: str | None = None

    work_modality: WorkModality = WorkModality.UNKNOWN
    seniority_level: SeniorityLevel = SeniorityLevel.UNKNOWN

    salary_min: float | None = Field(default=None, ge=0)
    salary_max: float | None = Field(default=None, ge=0)
    salary_currency: str | None = None

    url: str
    posted_at: datetime | None = None
    raw_payload: dict[str, Any] | None = None


class JobSource(ABC):
    """Abstract adapter interface that every job provider must implement."""

    source_name: str

    @abstractmethod
    def fetch_jobs(
        self,
        query: str | None = None,
        location: str | None = None,
        limit: int = 25,
    ) -> list[NormalizedJob]:
        """Fetch and normalize job postings from the underlying provider."""


def normalize_company_name(name: str) -> str:
    """Produce a canonical lowercase company key for deduplication."""
    cleaned = _WHITESPACE_RE.sub(" ", name.strip()).lower()
    return cleaned or "unknown"


def strip_html(raw_text: str) -> str:
    """Convert HTML job descriptions into clean, readable plain text."""
    unescaped = html.unescape(raw_text)
    without_tags = _HTML_TAG_RE.sub(" ", unescaped)
    return _WHITESPACE_RE.sub(" ", without_tags).strip()


def infer_seniority(title: str, description: str = "") -> SeniorityLevel:
    """Infer seniority bucket from job title (and fallback to description)."""
    text = title.lower()
    if any(token in text for token in ("intern", "internship", "practicante", "pasante", "trainee")):
        return SeniorityLevel.INTERN
    if any(token in text for token in ("lead", "staff", "principal", "architect", "head of")):
        return SeniorityLevel.LEAD
    if any(token in text for token in ("senior", "sr.", "sr ")):
        return SeniorityLevel.SENIOR
    if any(token in text for token in ("junior", "jr.", "jr ", "entry level", "entry-level")):
        return SeniorityLevel.JUNIOR
    if any(token in text for token in ("mid-level", "mid level", "semi senior", "ssr")):
        return SeniorityLevel.MID

    desc_lower = description.lower()
    if "internship" in desc_lower or "final-year" in desc_lower:
        return SeniorityLevel.INTERN
    return SeniorityLevel.UNKNOWN


def infer_modality(
    location: str | None = None,
    description: str = "",
    is_remote_flag: bool | None = None,
) -> WorkModality:
    """Infer work arrangement (remote, hybrid, onsite, unknown)."""
    if is_remote_flag is True:
        return WorkModality.REMOTE

    combined = f"{location or ''} {description[:400]}".lower()
    if "hybrid" in combined or "híbrido" in combined or "hibrido" in combined:
        return WorkModality.HYBRID
    if "remote" in combined or "remoto" in combined or "anywhere" in combined:
        return WorkModality.REMOTE
    if "on-site" in combined or "onsite" in combined or "presencial" in combined:
        return WorkModality.ONSITE
    return WorkModality.UNKNOWN


def parse_salary_range(raw_salary: str | None) -> tuple[float | None, float | None, str | None]:
    """Best-effort parser for free-text salary strings (e.g., '$60k - $80k USD')."""
    if not raw_salary:
        return None, None, None

    currency = None
    upper = raw_salary.upper()
    for code in ("USD", "EUR", "GBP", "CAD", "MXN", "ARS", "COP"):
        if code in upper:
            currency = code
            break
    if currency is None and "$" in raw_salary:
        currency = "USD"
    elif currency is None and "€" in raw_salary:
        currency = "EUR"

    values: list[float] = []
    for num_str, k_suffix in _SALARY_NUMBER_RE.findall(raw_salary):
        normalized_num = num_str.replace(",", "")
        try:
            val = float(normalized_num)
        except ValueError:
            continue
        if k_suffix:
            val *= 1000.0
        # Filter out small numbers like '40' hours/week unless scaled by k
        if val >= 5000:
            values.append(val)

    if not values:
        return None, None, None
    if len(values) == 1:
        return values[0], values[0], currency
    low, high = min(values[0], values[1]), max(values[0], values[1])
    return low, high, currency
