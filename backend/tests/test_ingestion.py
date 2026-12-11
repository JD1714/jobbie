"""Unit and integration tests for decoupled ingestion and skill extraction."""

from fastapi.testclient import TestClient

from app.ingestion.adapters import SeedDatasetAdapter
from app.ingestion.base import (
    infer_modality,
    infer_seniority,
    parse_salary_range,
    strip_html,
)
from app.ingestion.skill_extractor import SkillExtractor
from app.main import app
from app.models.oltp import SeniorityLevel, WorkModality


def test_skill_extractor_handles_aliases_and_special_symbols() -> None:
    """SkillExtractor should normalize aliases, match C++/C#/Next.js, and avoid substring bugs."""
    extractor = SkillExtractor()
    extracted = extractor.extract(
        title="Backend & BI Engineer (C++ / Next.js)",
        description=(
            "We use Postgres, PowerBI, C#, and NoSQL stores. "
            "Experience with Docker Compose and scikit-learn is a plus."
        ),
    )
    names = {item.name for item in extracted}

    assert "c++" in names
    assert "c#" in names
    assert "next.js" in names
    assert "postgresql" in names
    assert "power bi" in names
    assert "docker" in names
    assert "scikit-learn" in names
    # Ensure 'NoSQL' does NOT falsely trigger 'sql'
    assert "sql" not in names


def test_normalization_helpers() -> None:
    """Verify HTML stripping, seniority/modality inference, and salary parsing."""
    assert strip_html("<p>Hello <b>World</b> &amp; Python</p>") == "Hello World & Python"
    assert infer_seniority("Junior Backend Engineer") == SeniorityLevel.JUNIOR
    assert infer_seniority("Senior Data Architect") == SeniorityLevel.LEAD
    assert infer_seniority("Software Engineering Intern") == SeniorityLevel.INTERN
    assert infer_modality("Remote - LATAM", "") == WorkModality.REMOTE
    assert infer_modality("Buenos Aires", "Hybrid role 2 days/week") == WorkModality.HYBRID

    low, high, currency = parse_salary_range("$60k - $85k USD")
    assert (low, high, currency) == (60000.0, 85000.0, "USD")


def test_seed_adapter_filters() -> None:
    """SeedDatasetAdapter should filter by query, location, and limit."""
    adapter = SeedDatasetAdapter()
    bi_jobs = adapter.fetch_jobs(query="Power BI", limit=10)
    assert len(bi_jobs) >= 2
    assert all("power bi" in f"{j.title} {j.description}".lower() for j in bi_jobs)

    remote_jobs = adapter.fetch_jobs(location="Remote", limit=5)
    assert len(remote_jobs) == 5


def test_ingestion_sources_and_idempotent_run() -> None:
    """Running seed ingestion twice must be strictly idempotent (no duplicate inserts)."""
    client = TestClient(app)

    sources_resp = client.get("/api/v1/ingestion/sources")
    assert sources_resp.status_code == 200
    source_names = {item["name"] for item in sources_resp.json()}
    assert source_names == {"seed", "remotive", "jsearch"}

    first_run = client.post(
        "/api/v1/ingestion/run",
        json={"source": "seed", "limit": 24},
    )
    assert first_run.status_code == 200
    first_data = first_run.json()
    assert first_data["fetched"] == 24
    assert first_data["inserted"] + first_data["updated"] == 24

    # Second run with identical payload must insert 0 new jobs and 0 new skill links
    second_run = client.post(
        "/api/v1/ingestion/run",
        json={"source": "seed", "limit": 24},
    )
    assert second_run.status_code == 200
    second_data = second_run.json()
    assert second_data["fetched"] == 24
    assert second_data["inserted"] == 0
    assert second_data["updated"] == 24
    assert second_data["skills_linked"] == 0
