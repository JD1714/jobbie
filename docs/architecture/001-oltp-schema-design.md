# ADR-001: Normalized OLTP Database Schema & Dual-Schema Strategy

- **Status:** Accepted
- **Date:** 2026-12-10

## Context

Jobbie must simultaneously support:
1. Fast transactional operations for the web application (ingesting job postings, managing search profiles, tracking application status).
2. Analytical Business Intelligence queries (skill demand trends, salary distributions, personal skill gaps).
3. Future semantic matching using dense vector embeddings (Phase 5).

## Decision

We run a single **PostgreSQL 16** instance with the **`pgvector`** extension enabled and enforce strict logical separation using two schemas:

- **`oltp` (Third Normal Form — 3NF):**
  - `companies`: Deduplicated hiring organizations (`normalized_name` unique index).
  - `search_profiles`: User search criteria, target role, preferences, and optional resume text/embedding.
  - `job_postings`: Core job offers with a composite unique constraint `(source_name, external_id)` to guarantee idempotent ingestion, `raw_payload` (JSONB) for traceability/reprocessing, and a nullable `embedding vector(384)` column reserved for Phase 5.
  - `skills` & `job_posting_skills`: Canonical skill taxonomy and many-to-many junction table storing extraction confidence and requirement flags.
  - `applications`: Tracks user interactions (`saved`, `applied`, `interview`, `offer`, `rejected`, `dismissed`) per search profile and job posting. These lifecycle events also serve as supervised feedback labels for future ML ranking.
- **`dw` (Dimensional Star Schema — Phase 3):**
  - Populated via an ETL pipeline from `oltp` for BI tools (Power BI / Metabase) and analytical web dashboards.

## Consequences

- **Pros:** Single database service in Docker Compose; clean Alembic versioned migrations; zero ML overhead in Phases 1–4 while keeping the schema vector-ready; clean separation between OLTP writes and OLAP reads.
- **Trade-offs:** OLTP and OLAP share physical compute in local development; in high-scale production, `dw` could be moved to a read replica or dedicated analytical store without changing the dimensional model.
