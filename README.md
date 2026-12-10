# Jobbie

**Jobbie** is a modular job search assistant and labor-market intelligence platform designed to automate job discovery, track applications, surface Business Intelligence (BI) insights, and rank opportunities using semantic matching.

## Architecture Overview

Jobbie follows a **Data & Baseline First, ML Second** architecture powered by a single PostgreSQL + `pgvector` engine with strict logical separation:

- **`oltp` schema (3NF + Vector-ready):** Transactional tables for companies, job postings, skills, user search profiles, and application tracking.
- **`dw` schema (Star Schema):** Dimensional Data Warehouse populated via ETL for BI dashboards (web UI + Power BI / Metabase).
- **Decoupled Ingestion (Adapter Pattern):** Pluggable `JobSource` adapters supporting seed datasets and public job APIs without coupling core logic to any single provider.
- **Full-Stack Web:** FastAPI backend + Next.js frontend.

## Quick Start (Phase 1: Database & Backend Foundation)

1. Copy environment variables (already pre-configured for local development):
   ```bash
   cp .env.example .env
   ```

2. Start PostgreSQL with `pgvector`:
   ```bash
   docker compose up -d
   ```

3. Set up the Python virtual environment and run migrations:
   ```bash
   cd backend
   python -m venv .venv
   # Windows PowerShell: .\.venv\Scripts\Activate.ps1
   pip install -e ".[dev]"
   alembic upgrade head
   ```

4. Start the FastAPI server and check `/health`:
   ```bash
   uvicorn app.main:app --reload
   ```
