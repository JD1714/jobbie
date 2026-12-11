# ADR-002: Decoupled Job Ingestion via the Adapter Pattern

- **Status:** Accepted
- **Date:** 2026-12-11

## Context

Jobbie needs live job offers (including real LinkedIn apply links) for practical job hunting while remaining 100% reproducible for portfolio demonstrations and automated tests. Directly scraping authenticated LinkedIn sessions violates platform Terms of Service and risks account bans.

## Decision

1. **Adapter Pattern (`JobSource` + `NormalizedJob`):** Every external or local job provider implements a single `JobSource.fetch_jobs()` contract returning provider-agnostic `NormalizedJob` DTOs.
2. **Hybrid Sources:**
   - `SeedDatasetAdapter`: Curated local JSON dataset for deterministic tests and BI demos.
   - `RemotiveAdapter`: Free live public API for remote tech roles (zero API key friction).
   - `JSearchAdapter`: Optional RapidAPI integration querying Google for Jobs to retrieve live LinkedIn, Indeed, and Glassdoor listings safely.
3. **Idempotent Persistence:** `IngestionService` upserts postings using the composite unique key `(source_name, external_id)` and deduplicates companies by `normalized_name`.
4. **Taxonomy-Based Skill Extraction:** A compiled regex extractor (`data/skills_taxonomy.json`) normalizes aliases and handles non-word tokens (`C++`, `C#`, `Next.js`) to populate `oltp.skills` and `oltp.job_posting_skills` at ingestion time.

## Consequences

- **Pros:** Adding or replacing job providers requires zero changes to the database schema, ETL/BI layer, web API, or frontend. Repeated ingestion runs are safe and idempotent.
- **Trade-offs:** Regex taxonomy extraction may miss newly invented niche frameworks until added to `skills_taxonomy.json`; semantic embeddings in Phase 5 will complement this structured layer.
