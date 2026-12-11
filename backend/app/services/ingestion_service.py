"""Idempotent job ingestion service bridging JobSource adapters to the OLTP schema."""

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ingestion.adapters import JSearchAdapter, RemotiveAdapter, SeedDatasetAdapter
from app.ingestion.base import JobSource, NormalizedJob, normalize_company_name
from app.ingestion.skill_extractor import SkillExtractor
from app.models.oltp import Company, JobPosting, JobPostingSkill, Skill


class IngestionSummary(BaseModel):
    """Structured report returned after an ingestion run."""

    source: str
    fetched: int
    inserted: int
    updated: int
    skills_linked: int


def get_job_source(source_name: str) -> JobSource:
    """Factory that resolves a source name to its concrete JobSource adapter."""
    normalized = source_name.strip().lower()
    if normalized == "seed":
        return SeedDatasetAdapter()
    if normalized == "remotive":
        return RemotiveAdapter()
    if normalized == "jsearch":
        return JSearchAdapter()
    raise ValueError(f"Unsupported job source '{source_name}'. Choose from: seed, remotive, jsearch.")


class IngestionService:
    """Orchestrates fetching, deduplicating, skill extraction, and OLTP persistence."""

    def __init__(self, db: Session, skill_extractor: SkillExtractor | None = None) -> None:
        self.db = db
        self.skill_extractor = skill_extractor or SkillExtractor()

    def run(
        self,
        source: JobSource,
        query: str | None = None,
        location: str | None = None,
        limit: int = 25,
    ) -> IngestionSummary:
        """Execute an end-to-end idempotent ingestion batch."""
        jobs = source.fetch_jobs(query=query, location=location, limit=limit)

        company_cache: dict[str, Company] = {}
        skill_cache: dict[str, Skill] = {}

        inserted = 0
        updated = 0
        skills_linked = 0

        for normalized in jobs:
            company = self._get_or_create_company(normalized, company_cache)
            posting, was_inserted = self._upsert_job_posting(normalized, company)
            if was_inserted:
                inserted += 1
            else:
                updated += 1

            skills_linked += self._sync_skills(posting, skill_cache)

        self.db.commit()

        return IngestionSummary(
            source=source.source_name,
            fetched=len(jobs),
            inserted=inserted,
            updated=updated,
            skills_linked=skills_linked,
        )

    def _get_or_create_company(
        self,
        job: NormalizedJob,
        cache: dict[str, Company],
    ) -> Company:
        norm_name = normalize_company_name(job.company_name)
        if norm_name in cache:
            return cache[norm_name]

        existing = self.db.scalar(
            select(Company).where(Company.normalized_name == norm_name)
        )
        if existing is not None:
            cache[norm_name] = existing
            return existing

        company = Company(
            name=job.company_name.strip() or "Unknown Company",
            normalized_name=norm_name,
            industry=job.company_industry,
            website_url=job.company_website,
        )
        self.db.add(company)
        self.db.flush()  # Populate company.id immediately for FK references
        cache[norm_name] = company
        return company

    def _upsert_job_posting(
        self,
        job: NormalizedJob,
        company: Company,
    ) -> tuple[JobPosting, bool]:
        existing = self.db.scalar(
            select(JobPosting).where(
                JobPosting.source_name == job.source_name,
                JobPosting.external_id == job.external_id,
            )
        )

        if existing is None:
            posting = JobPosting(
                company_id=company.id,
                source_name=job.source_name,
                external_id=job.external_id,
                title=job.title,
                description=job.description,
                location=job.location,
                country=job.country,
                work_modality=job.work_modality.value,
                seniority_level=job.seniority_level.value,
                salary_min=job.salary_min,
                salary_max=job.salary_max,
                salary_currency=job.salary_currency,
                url=job.url,
                posted_at=job.posted_at,
                raw_payload=job.raw_payload,
            )
            self.db.add(posting)
            self.db.flush()
            return posting, True

        # Idempotent update of mutable attributes
        existing.company_id = company.id
        existing.title = job.title
        existing.description = job.description
        existing.location = job.location
        existing.country = job.country
        existing.work_modality = job.work_modality.value
        existing.seniority_level = job.seniority_level.value
        existing.salary_min = job.salary_min
        existing.salary_max = job.salary_max
        existing.salary_currency = job.salary_currency
        existing.url = job.url
        existing.posted_at = job.posted_at
        existing.raw_payload = job.raw_payload
        self.db.flush()
        return existing, False

    def _get_or_create_skill(
        self,
        name: str,
        category: str,
        cache: dict[str, Skill],
    ) -> Skill:
        if name in cache:
            return cache[name]

        existing = self.db.scalar(select(Skill).where(Skill.name == name))
        if existing is not None:
            cache[name] = existing
            return existing

        skill = Skill(name=name, category=category)
        self.db.add(skill)
        self.db.flush()
        cache[name] = skill
        return skill

    def _sync_skills(
        self,
        posting: JobPosting,
        skill_cache: dict[str, Skill],
    ) -> int:
        extracted = self.skill_extractor.extract(posting.title, posting.description)
        if not extracted:
            return 0

        existing_skill_ids = set(
            self.db.scalars(
                select(JobPostingSkill.skill_id).where(
                    JobPostingSkill.job_posting_id == posting.id
                )
            ).all()
        )

        newly_linked = 0
        for item in extracted:
            skill = self._get_or_create_skill(item.name, item.category, skill_cache)
            if skill.id in existing_skill_ids:
                continue

            self.db.add(
                JobPostingSkill(
                    job_posting_id=posting.id,
                    skill_id=skill.id,
                    is_required=True,
                    confidence=item.confidence,
                )
            )
            existing_skill_ids.add(skill.id)
            newly_linked += 1

        return newly_linked
