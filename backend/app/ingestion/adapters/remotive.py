"""Remotive public API adapter (free, live remote tech job postings, no API key required)."""

from datetime import datetime

import httpx

from app.ingestion.base import (
    JobSource,
    NormalizedJob,
    infer_seniority,
    parse_salary_range,
    strip_html,
)
from app.models.oltp import WorkModality


class RemotiveAdapter(JobSource):
    """Fetches live remote tech jobs from Remotive's public JSON API."""

    source_name = "remotive"
    API_URL = "https://remotive.com/api/remote-jobs"

    def __init__(self, timeout_seconds: float = 15.0) -> None:
        self.timeout_seconds = timeout_seconds

    def fetch_jobs(
        self,
        query: str | None = None,
        location: str | None = None,
        limit: int = 25,
    ) -> list[NormalizedJob]:
        """Query Remotive API and normalize responses into `NormalizedJob` objects."""
        params: dict[str, str | int] = {"limit": limit}
        if query:
            params["search"] = query.strip()

        with httpx.Client(timeout=self.timeout_seconds) as client:
            response = client.get(self.API_URL, params=params)
            response.raise_for_status()
            payload = response.json()

        raw_jobs = payload.get("jobs", [])
        location_lower = location.strip().lower() if location else None
        normalized: list[NormalizedJob] = []

        for item in raw_jobs:
            candidate_loc = item.get("candidate_required_location") or "Worldwide"
            if location_lower and location_lower not in candidate_loc.lower():
                continue

            clean_desc = strip_html(item.get("description") or "")
            salary_min, salary_max, salary_currency = parse_salary_range(item.get("salary"))

            posted_at = None
            pub_date = item.get("publication_date")
            if pub_date:
                try:
                    posted_at = datetime.fromisoformat(pub_date)
                except ValueError:
                    posted_at = None

            normalized.append(
                NormalizedJob(
                    source_name=self.source_name,
                    external_id=str(item["id"]),
                    company_name=item.get("company_name") or "Unknown Company",
                    company_industry=item.get("category"),
                    title=item.get("title") or "Untitled Role",
                    description=clean_desc,
                    location=candidate_loc,
                    country="Remote",
                    work_modality=WorkModality.REMOTE,
                    seniority_level=infer_seniority(item.get("title") or "", clean_desc),
                    salary_min=salary_min,
                    salary_max=salary_max,
                    salary_currency=salary_currency,
                    url=item.get("url") or "https://remotive.com",
                    posted_at=posted_at,
                    raw_payload=item,
                )
            )
            if len(normalized) >= limit:
                break

        return normalized
