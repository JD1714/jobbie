# ADR-003: Kimball Star Schema Data Warehouse & OLTP-to-DW ETL

- **Status:** Accepted
- **Date:** 2026-12-11

## Context

Running analytical Business Intelligence queries (skill demand, salary distributions, market trends) directly against normalized 3NF `oltp` tables mixes operational and analytical workloads and complicates BI tool consumption (Power BI / Metabase).

## Decision

We implement a **Kimball Star Schema** under the dedicated `dw` PostgreSQL schema:

- **Fact Table (`dw.fact_job_postings`):** Grain = 1 row per unique job posting. Stores additive/semi-additive numeric measures (`salary_min`, `salary_max`, `salary_mid`, `has_salary`, `skill_count`, `posting_count`) and degenerate dimensions (`source_name`, `job_title`, `salary_currency`).
- **Dimensions:**
  - `dw.dim_date` (daily grain, `date_key = YYYYMMDD`).
  - `dw.dim_company` (with `industry` denormalized into the dimension).
  - `dw.dim_location` (`location_name`, `country`, `is_remote`).
  - `dw.dim_role` (`role_family`, `seniority_level`, `work_modality`).
  - `dw.dim_skill` (`skill_name`, `category`).
- **Bridge Table (`dw.bridge_job_skill`):** Resolves the many-to-many relationship between `fact_job_postings` and `dim_skill` without causing fan-out (double counting) on salary or posting-count aggregations.
- **Idempotent ETL (`OLTPToDWETL`):** Extracts from `oltp.*`, transforms role families and midpoint salaries, and upserts into `dw.*` inside a single transaction.

## Consequences

- **Pros:** BI tools (Power BI, Metabase) and web analytics endpoints can query clean star joins with guaranteed non-inflated salary metrics; ETL runs are safe to re-execute at any time.
- **Trade-offs:** Full refresh works cleanly at portfolio scale (thousands of postings); at millions of rows, incremental watermark loading by `ingested_at` would be added.
