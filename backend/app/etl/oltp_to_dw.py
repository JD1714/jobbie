"""Idempotent ETL pipeline transforming `oltp.*` operational data into the `dw.*` Star Schema."""

from datetime import date, datetime

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.dw import (
    BridgeJobSkill,
    DimCompany,
    DimDate,
    DimLocation,
    DimRole,
    DimSkill,
    FactJobPosting,
)
from app.models.oltp import JobPosting, JobPostingSkill


class ETLSummary(BaseModel):
    """Structured report returned after an OLTP -> DW ETL run."""

    postings_processed: int
    dates_created: int
    companies_upserted: int
    locations_created: int
    roles_created: int
    skills_upserted: int
    facts_inserted: int
    facts_updated: int
    bridge_rows_synced: int


def classify_role_family(title: str) -> str:
    """Transform a raw job title into a clean analytical role bucket."""
    lower = title.lower()
    if any(
        k in lower
        for k in ("machine learning", "deep learning", "ml ", "ml/", "ai ", "llm", "nlp", "data scien")
    ):
        return "ML / AI"
    if any(
        k in lower
        for k in ("bi ", "bi/", "business intelligence", "data engineer", "data analyst", "analytics", "reporting", "data & bi")
    ):
        return "Data / BI"
    if any(k in lower for k in ("full-stack", "full stack", "fullstack")):
        return "Full-Stack"
    if any(k in lower for k in ("frontend", "front-end", "front end", "react", "ui engineer")):
        return "Frontend"
    if any(k in lower for k in ("backend", "back-end", "back end", "python developer", "java ", "golang", "api")):
        return "Backend"
    return "Other"


def compute_salary_mid(salary_min: float | None, salary_max: float | None) -> float | None:
    """Compute midpoint salary for consistent BI aggregations."""
    if salary_min is not None and salary_max is not None:
        return round((float(salary_min) + float(salary_max)) / 2.0, 2)
    if salary_min is not None:
        return float(salary_min)
    if salary_max is not None:
        return float(salary_max)
    return None


class OLTPToDWETL:
    """Extracts operational OLTP records, transforms attributes, and loads the `dw` Star Schema."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def run(self) -> ETLSummary:
        """Execute a full idempotent ETL refresh from `oltp` to `dw`."""
        # 1. EXTRACT: Eagerly load postings with their company and linked skills
        postings = list(
            self.db.scalars(
                select(JobPosting).options(
                    selectinload(JobPosting.company),
                    selectinload(JobPosting.skill_links).selectinload(JobPostingSkill.skill),
                )
            ).all()
        )

        # In-memory caches to minimize dimension lookup queries during the batch
        date_cache: dict[int, DimDate] = {}
        company_cache: dict[int, DimCompany] = {}
        location_cache: dict[tuple[str, str], DimLocation] = {}
        role_cache: dict[tuple[str, str, str], DimRole] = {}
        skill_cache: dict[int, DimSkill] = {}

        dates_created = 0
        companies_upserted = 0
        locations_created = 0
        roles_created = 0
        skills_upserted = 0
        facts_inserted = 0
        facts_updated = 0
        bridge_rows_synced = 0

        # 2. TRANSFORM & LOAD
        for posting in postings:
            ref_dt: datetime = posting.posted_at or posting.ingested_at
            dim_date, d_created = self._get_or_create_date(ref_dt.date(), date_cache)
            if d_created:
                dates_created += 1

            dim_company, c_touched = self._upsert_company(posting, company_cache)
            if c_touched:
                companies_upserted += 1

            dim_location, l_created = self._get_or_create_location(posting, location_cache)
            if l_created:
                locations_created += 1

            role_family = classify_role_family(posting.title)
            dim_role, r_created = self._get_or_create_role(
                role_family=role_family,
                seniority_level=posting.seniority_level,
                work_modality=posting.work_modality,
                cache=role_cache,
            )
            if r_created:
                roles_created += 1

            fact, was_inserted = self._upsert_fact(
                posting=posting,
                date_key=dim_date.date_key,
                company_key=dim_company.company_key,
                location_key=dim_location.location_key,
                role_key=dim_role.role_key,
            )
            if was_inserted:
                facts_inserted += 1
            else:
                facts_updated += 1

            # Sync N:M skills via BridgeJobSkill -> DimSkill
            existing_bridge_skill_keys = set(
                self.db.scalars(
                    select(BridgeJobSkill.skill_key).where(
                        BridgeJobSkill.job_posting_key == fact.job_posting_key
                    )
                ).all()
            )
            for link in posting.skill_links:
                dim_skill, s_touched = self._upsert_skill(
                    source_skill_id=link.skill.id,
                    skill_name=link.skill.name,
                    category=link.skill.category,
                    cache=skill_cache,
                )
                if s_touched:
                    skills_upserted += 1

                if dim_skill.skill_key not in existing_bridge_skill_keys:
                    self.db.add(
                        BridgeJobSkill(
                            job_posting_key=fact.job_posting_key,
                            skill_key=dim_skill.skill_key,
                            is_required=link.is_required,
                            confidence=link.confidence,
                        )
                    )
                    existing_bridge_skill_keys.add(dim_skill.skill_key)
                    bridge_rows_synced += 1

        self.db.commit()

        return ETLSummary(
            postings_processed=len(postings),
            dates_created=dates_created,
            companies_upserted=companies_upserted,
            locations_created=locations_created,
            roles_created=roles_created,
            skills_upserted=skills_upserted,
            facts_inserted=facts_inserted,
            facts_updated=facts_updated,
            bridge_rows_synced=bridge_rows_synced,
        )

    def _get_or_create_date(
        self,
        day: date,
        cache: dict[int, DimDate],
    ) -> tuple[DimDate, bool]:
        date_key = int(day.strftime("%Y%m%d"))
        if date_key in cache:
            return cache[date_key], False

        existing = self.db.get(DimDate, date_key)
        if existing is not None:
            cache[date_key] = existing
            return existing, False

        dim_date = DimDate(
            date_key=date_key,
            full_date=day,
            year=day.year,
            quarter=(day.month - 1) // 3 + 1,
            month=day.month,
            month_name=day.strftime("%B"),
            week_of_year=day.isocalendar().week,
            day_of_week=day.strftime("%A"),
            is_weekend=day.weekday() >= 5,
        )
        self.db.add(dim_date)
        self.db.flush()
        cache[date_key] = dim_date
        return dim_date, True

    def _upsert_company(
        self,
        posting: JobPosting,
        cache: dict[int, DimCompany],
    ) -> tuple[DimCompany, bool]:
        src = posting.company
        if src.id in cache:
            return cache[src.id], False

        existing = self.db.scalar(
            select(DimCompany).where(DimCompany.source_company_id == src.id)
        )
        industry = (src.industry or "Unknown").strip() or "Unknown"
        if existing is not None:
            existing.company_name = src.name
            existing.industry = industry
            existing.website_url = src.website_url
            cache[src.id] = existing
            return existing, False

        dim_company = DimCompany(
            source_company_id=src.id,
            company_name=src.name,
            industry=industry,
            website_url=src.website_url,
        )
        self.db.add(dim_company)
        self.db.flush()
        cache[src.id] = dim_company
        return dim_company, True

    def _get_or_create_location(
        self,
        posting: JobPosting,
        cache: dict[tuple[str, str], DimLocation],
    ) -> tuple[DimLocation, bool]:
        loc_name = (posting.location or "Unknown").strip() or "Unknown"
        country = (posting.country or "Unknown").strip() or "Unknown"
        key = (loc_name, country)
        if key in cache:
            return cache[key], False

        existing = self.db.scalar(
            select(DimLocation).where(
                DimLocation.location_name == loc_name,
                DimLocation.country == country,
            )
        )
        if existing is not None:
            cache[key] = existing
            return existing, False

        is_remote = (
            posting.work_modality == "remote"
            or "remote" in loc_name.lower()
            or country.lower() == "remote"
        )
        dim_location = DimLocation(
            location_name=loc_name,
            country=country,
            is_remote=is_remote,
        )
        self.db.add(dim_location)
        self.db.flush()
        cache[key] = dim_location
        return dim_location, True

    def _get_or_create_role(
        self,
        role_family: str,
        seniority_level: str,
        work_modality: str,
        cache: dict[tuple[str, str, str], DimRole],
    ) -> tuple[DimRole, bool]:
        key = (role_family, seniority_level, work_modality)
        if key in cache:
            return cache[key], False

        existing = self.db.scalar(
            select(DimRole).where(
                DimRole.role_family == role_family,
                DimRole.seniority_level == seniority_level,
                DimRole.work_modality == work_modality,
            )
        )
        if existing is not None:
            cache[key] = existing
            return existing, False

        dim_role = DimRole(
            role_family=role_family,
            seniority_level=seniority_level,
            work_modality=work_modality,
        )
        self.db.add(dim_role)
        self.db.flush()
        cache[key] = dim_role
        return dim_role, True

    def _upsert_skill(
        self,
        source_skill_id: int,
        skill_name: str,
        category: str,
        cache: dict[int, DimSkill],
    ) -> tuple[DimSkill, bool]:
        if source_skill_id in cache:
            return cache[source_skill_id], False

        existing = self.db.scalar(
            select(DimSkill).where(DimSkill.source_skill_id == source_skill_id)
        )
        if existing is not None:
            existing.skill_name = skill_name
            existing.category = category
            cache[source_skill_id] = existing
            return existing, False

        dim_skill = DimSkill(
            source_skill_id=source_skill_id,
            skill_name=skill_name,
            category=category,
        )
        self.db.add(dim_skill)
        self.db.flush()
        cache[source_skill_id] = dim_skill
        return dim_skill, True

    def _upsert_fact(
        self,
        posting: JobPosting,
        date_key: int,
        company_key: int,
        location_key: int,
        role_key: int,
    ) -> tuple[FactJobPosting, bool]:
        salary_mid = compute_salary_mid(posting.salary_min, posting.salary_max)
        has_salary = 1 if salary_mid is not None else 0
        skill_count = len(posting.skill_links)

        existing = self.db.scalar(
            select(FactJobPosting).where(FactJobPosting.source_job_posting_id == posting.id)
        )
        if existing is None:
            fact = FactJobPosting(
                source_job_posting_id=posting.id,
                date_key=date_key,
                company_key=company_key,
                location_key=location_key,
                role_key=role_key,
                source_name=posting.source_name,
                job_title=posting.title,
                salary_currency=posting.salary_currency,
                salary_min=posting.salary_min,
                salary_max=posting.salary_max,
                salary_mid=salary_mid,
                has_salary=has_salary,
                skill_count=skill_count,
                posting_count=1,
                is_active=posting.is_active,
            )
            self.db.add(fact)
            self.db.flush()
            return fact, True

        existing.date_key = date_key
        existing.company_key = company_key
        existing.location_key = location_key
        existing.role_key = role_key
        existing.source_name = posting.source_name
        existing.job_title = posting.title
        existing.salary_currency = posting.salary_currency
        existing.salary_min = posting.salary_min
        existing.salary_max = posting.salary_max
        existing.salary_mid = salary_mid
        existing.has_salary = has_salary
        existing.skill_count = skill_count
        existing.is_active = posting.is_active
        self.db.flush()
        return existing, False
