"""Seed dataset adapter for reproducible development, testing, and portfolio demos."""

import json
from datetime import datetime
from pathlib import Path

from app.core.config import get_settings
from app.ingestion.base import JobSource, NormalizedJob
from app.models.oltp import SeniorityLevel, WorkModality


class SeedDatasetAdapter(JobSource):
    """Loads curated job postings from a local JSON seed file."""

    source_name = "seed"

    def __init__(self, seed_file: Path | None = None) -> None:
        settings = get_settings()
        self.seed_file = seed_file or (settings.data_dir / "seed_jobs.json")

    def fetch_jobs(
        self,
        query: str | None = None,
        location: str | None = None,
        limit: int = 25,
    ) -> list[NormalizedJob]:
        """Read seed jobs and apply optional case-insensitive filtering."""
        raw_items = json.loads(self.seed_file.read_text(encoding="utf-8"))
        jobs: list[NormalizedJob] = []

        query_lower = query.strip().lower() if query else None
        location_lower = location.strip().lower() if location else None

        for item in raw_items:
            if query_lower:
                searchable = f"{item['title']} {item['description']} {item['company_name']}".lower()
                if query_lower not in searchable:
                    continue
            if location_lower:
                loc_text = f"{item.get('location') or ''} {item.get('country') or ''}".lower()
                if location_lower not in loc_text:
                    continue

            posted_at = (
                datetime.fromisoformat(item["posted_at"])
                if item.get("posted_at")
                else None
            )

            jobs.append(
                NormalizedJob(
                    source_name=self.source_name,
                    external_id=str(item["external_id"]),
                    company_name=item["company_name"],
                    company_industry=item.get("company_industry"),
                    company_website=item.get("company_website"),
                    title=item["title"],
                    description=item["description"],
                    location=item.get("location"),
                    country=item.get("country"),
                    work_modality=WorkModality(item.get("work_modality", "unknown")),
                    seniority_level=SeniorityLevel(item.get("seniority_level", "unknown")),
                    salary_min=item.get("salary_min"),
                    salary_max=item.get("salary_max"),
                    salary_currency=item.get("salary_currency"),
                    url=item["url"],
                    posted_at=posted_at,
                    raw_payload=item,
                )
            )
            if len(jobs) >= limit:
                break

        return jobs
