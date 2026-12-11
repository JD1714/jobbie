"""JSearch (RapidAPI) adapter for live LinkedIn, Indeed, and Glassdoor jobs via Google for Jobs."""

from datetime import datetime

import httpx

from app.core.config import get_settings
from app.ingestion.base import (
    JobSource,
    NormalizedJob,
    infer_modality,
    infer_seniority,
    strip_html,
)


class JSearchAdapter(JobSource):
    """Fetches real job listings (including LinkedIn apply links) via JSearch API."""

    source_name = "jsearch"
    API_URL = "https://jsearch.p.rapidapi.com/search"

    def __init__(
        self,
        api_key: str | None = None,
        api_host: str | None = None,
        timeout_seconds: float = 20.0,
    ) -> None:
        settings = get_settings()
        self.api_key = api_key or settings.jsearch_api_key
        self.api_host = api_host or settings.jsearch_api_host
        self.timeout_seconds = timeout_seconds

    def fetch_jobs(
        self,
        query: str | None = None,
        location: str | None = None,
        limit: int = 25,
    ) -> list[NormalizedJob]:
        """Fetch live job postings from JSearch and normalize them."""
        if not self.api_key:
            raise ValueError(
                "JSEARCH_API_KEY is not configured. Add your free RapidAPI JSearch key to .env "
                "to ingest live LinkedIn/Google-for-Jobs offers."
            )

        search_query = (query or "software engineer").strip()
        if location:
            search_query = f"{search_query} in {location.strip()}"

        headers = {
            "X-RapidAPI-Key": self.api_key,
            "X-RapidAPI-Host": self.api_host,
        }
        params = {
            "query": search_query,
            "page": "1",
            "num_pages": str(max(1, min(3, (limit + 9) // 10))),
        }

        with httpx.Client(timeout=self.timeout_seconds) as client:
            response = client.get(self.API_URL, headers=headers, params=params)
            response.raise_for_status()
            payload = response.json()

        raw_jobs = payload.get("data", [])
        normalized: list[NormalizedJob] = []

        for item in raw_jobs[:limit]:
            title = item.get("job_title") or "Untitled Role"
            description = strip_html(item.get("job_description") or "")
            city = item.get("job_city")
            country = item.get("job_country")
            loc_parts = [p for p in (city, item.get("job_state"), country) if p]
            location_str = ", ".join(loc_parts) if loc_parts else None

            posted_at = None
            raw_posted = item.get("job_posted_at_datetime_utc")
            if raw_posted:
                try:
                    posted_at = datetime.fromisoformat(raw_posted)
                except ValueError:
                    posted_at = None

            publisher = (item.get("job_publisher") or "").strip().lower()
            effective_source = f"jsearch:{publisher}" if publisher else self.source_name

            sal_min = item.get("job_min_salary")
            sal_max = item.get("job_max_salary")
            if sal_min is not None and sal_max is not None and sal_max < sal_min:
                sal_min, sal_max = sal_max, sal_min

            normalized.append(
                NormalizedJob(
                    source_name=effective_source,
                    external_id=str(item["job_id"]),
                    company_name=item.get("employer_name") or "Unknown Company",
                    company_website=item.get("employer_website"),
                    title=title,
                    description=description,
                    location=location_str,
                    country=country,
                    work_modality=infer_modality(
                        location_str, description, is_remote_flag=item.get("job_is_remote")
                    ),
                    seniority_level=infer_seniority(title, description),
                    salary_min=sal_min,
                    salary_max=sal_max,
                    salary_currency=item.get("job_salary_currency"),
                    url=item.get("job_apply_link") or item.get("job_google_link") or "",
                    posted_at=posted_at,
                    raw_payload=item,
                )
            )

        return normalized
