"""Unit and integration tests for the OLTP -> DW Star Schema ETL pipeline."""

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.etl.bi_queries import get_postings_by_modality
from app.etl.oltp_to_dw import classify_role_family, compute_salary_mid
from app.main import app


def test_role_family_classification() -> None:
    """Verify role title bucketing for `dw.dim_role`."""
    assert classify_role_family("Junior Backend Engineer (Python / FastAPI)") == "Backend"
    assert classify_role_family("Business Intelligence Analyst") == "Data / BI"
    assert classify_role_family("Machine Learning Engineer (NLP & Embeddings)") == "ML / AI"
    assert classify_role_family("Full-Stack Developer (Next.js + FastAPI)") == "Full-Stack"
    assert classify_role_family("Frontend Engineer (React / TypeScript)") == "Frontend"


def test_compute_salary_mid() -> None:
    """Verify midpoint salary calculation handles ranges, single bounds, and nulls."""
    assert compute_salary_mid(30000, 40000) == 35000.0
    assert compute_salary_mid(50000, None) == 50000.0
    assert compute_salary_mid(None, 70000) == 70000.0
    assert compute_salary_mid(None, None) is None


def test_etl_endpoint_is_idempotent_and_populates_dw() -> None:
    """Running ETL twice must populate `dw.*` cleanly without duplicating facts or bridge rows."""
    client = TestClient(app)

    # Ensure seed data is present in OLTP first
    seed_resp = client.post("/api/v1/ingestion/run", json={"source": "seed", "limit": 24})
    assert seed_resp.status_code == 200

    first_etl = client.post("/api/v1/etl/run")
    assert first_etl.status_code == 200
    first_data = first_etl.json()
    assert first_data["postings_processed"] >= 24
    assert first_data["facts_inserted"] + first_data["facts_updated"] == first_data["postings_processed"]

    # Second run must be strictly idempotent
    second_etl = client.post("/api/v1/etl/run")
    assert second_etl.status_code == 200
    second_data = second_etl.json()
    assert second_data["facts_inserted"] == 0
    assert second_data["bridge_rows_synced"] == 0
    assert second_data["dates_created"] == 0

    # Verify reference BI query returns active modality breakdown from `dw.*`
    with SessionLocal() as db:
        modalities = get_postings_by_modality(db)
    assert len(modalities) >= 3
    total = sum(row["job_count"] for row in modalities)
    assert total >= 24
