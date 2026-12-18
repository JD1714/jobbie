"""Analytical Business Intelligence queries against the `dw.*` Star Schema.

Uses parameterized raw SQL via SQLAlchemy `text()` for predictable OLAP query
plans and clean separation from operational OLTP models.
"""

from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


def get_postings_by_modality(db: Session) -> list[dict[str, Any]]:
    """Return active job posting counts grouped by work modality."""
    query = text(
        """
        SELECT
            r.work_modality,
            SUM(f.posting_count)::int AS job_count
        FROM dw.fact_job_postings AS f
        JOIN dw.dim_role AS r ON f.role_key = r.role_key
        WHERE f.is_active = TRUE
        GROUP BY r.work_modality
        ORDER BY job_count DESC, r.work_modality ASC
        """
    )
    rows = db.execute(query).mappings().all()
    return [dict(row) for row in rows]


def get_top_skills(db: Session, limit: int = 10) -> list[dict[str, Any]]:
    """Return the most demanded skills across active postings via the N:M bridge table."""
    query = text(
        """
        SELECT
            s.skill_name,
            s.category,
            COUNT(f.job_posting_key)::int AS job_count
        FROM dw.fact_job_postings AS f
        JOIN dw.bridge_job_skill AS b ON b.job_posting_key = f.job_posting_key
        JOIN dw.dim_skill AS s ON b.skill_key = s.skill_key
        WHERE f.is_active = TRUE
        GROUP BY
            s.skill_name,
            s.category
        ORDER BY job_count DESC, s.skill_name ASC
        LIMIT :limit
        """
    )
    rows = db.execute(query, {"limit": limit}).mappings().all()
    return [dict(row) for row in rows]


def get_avg_salary_by_seniority_and_modality(db: Session) -> list[dict[str, Any]]:
    """Return average midpoint salary grouped by seniority level and work modality.

    Queries `dw.fact_job_postings` directly with `dw.dim_role` (without joining
    `dw.bridge_job_skill`) to guarantee zero fan-out on salary aggregations.
    """
    query = text(
        """
        SELECT
            r.seniority_level,
            r.work_modality,
            COUNT(f.job_posting_key)::int AS job_count,
            ROUND(AVG(f.salary_mid)::numeric, 2)::float AS avg_salary_mid
        FROM dw.fact_job_postings AS f
        JOIN dw.dim_role AS r ON f.role_key = r.role_key
        WHERE f.is_active = TRUE
          AND f.has_salary = 1
        GROUP BY
            r.seniority_level,
            r.work_modality
        ORDER BY avg_salary_mid DESC, r.seniority_level ASC, r.work_modality ASC
        """
    )
    rows = db.execute(query).mappings().all()
    return [dict(row) for row in rows]
