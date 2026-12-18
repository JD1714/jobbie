"""Integration tests for analytical BI queries against the `dw.*` Star Schema."""

from app.core.database import SessionLocal
from app.etl.bi_queries import (
    get_avg_salary_by_seniority_and_modality,
    get_top_skills,
)


def test_top_skills_query() -> None:
    """`get_top_skills` should join Fact -> Bridge -> DimSkill and respect limit."""
    with SessionLocal() as db:
        results = get_top_skills(db, limit=5)

    assert len(results) == 5
    for row in results:
        assert set(row.keys()) == {"skill_name", "category", "job_count"}
        assert isinstance(row["job_count"], int)
        assert row["job_count"] > 0

    counts = [row["job_count"] for row in results]
    assert counts == sorted(counts, reverse=True)
    assert results[0]["skill_name"] == "python"


def test_avg_salary_by_seniority_and_modality_avoids_fanout() -> None:
    """`get_avg_salary_by_seniority_and_modality` should aggregate without double counting."""
    with SessionLocal() as db:
        results = get_avg_salary_by_seniority_and_modality(db)

    assert len(results) >= 4
    for row in results:
        assert set(row.keys()) == {
            "seniority_level",
            "work_modality",
            "job_count",
            "avg_salary_mid",
        }
        assert row["job_count"] > 0
        assert row["avg_salary_mid"] > 0

    salaries = [row["avg_salary_mid"] for row in results]
    assert salaries == sorted(salaries, reverse=True)

    # Total job_count across groups must match active postings with salary (no bridge fan-out)
    total_counted = sum(row["job_count"] for row in results)
    assert total_counted == 24
