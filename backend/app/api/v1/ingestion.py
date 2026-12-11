"""Ingestion API endpoints for triggering and inspecting job sources."""

from typing import Annotated, Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.services.ingestion_service import IngestionService, IngestionSummary, get_job_source

router = APIRouter(prefix="/api/v1/ingestion", tags=["ingestion"])


class IngestionRunRequest(BaseModel):
    """Payload to trigger a job ingestion batch."""

    source: Literal["seed", "remotive", "jsearch"] = Field(
        default="seed",
        description="Job source adapter to execute.",
    )
    query: str | None = Field(
        default=None,
        description="Optional keyword or role filter (e.g. 'python', 'data analyst').",
    )
    location: str | None = Field(
        default=None,
        description="Optional location filter (e.g. 'LATAM', 'Remote', 'Spain').",
    )
    limit: int = Field(
        default=25,
        ge=1,
        le=100,
        description="Maximum number of offers to fetch.",
    )


class SourceInfo(BaseModel):
    """Metadata describing a configured job source adapter."""

    name: str
    description: str
    requires_api_key: bool
    configured: bool


@router.get("/sources", response_model=list[SourceInfo])
def list_sources() -> list[SourceInfo]:
    """List available job source adapters and their configuration status."""
    settings = get_settings()
    return [
        SourceInfo(
            name="seed",
            description="Curated local dataset for reproducible development, testing, and BI demos.",
            requires_api_key=False,
            configured=True,
        ),
        SourceInfo(
            name="remotive",
            description="Live public API of remote tech job postings (no API key required).",
            requires_api_key=False,
            configured=True,
        ),
        SourceInfo(
            name="jsearch",
            description="Live LinkedIn, Indeed, and Glassdoor offers via RapidAPI Google for Jobs.",
            requires_api_key=True,
            configured=bool(settings.jsearch_api_key),
        ),
    ]


@router.post("/run", response_model=IngestionSummary)
def run_ingestion(
    payload: IngestionRunRequest,
    db: Annotated[Session, Depends(get_db)],
) -> IngestionSummary:
    """Trigger an idempotent ingestion run from the requested job source."""
    try:
        source = get_job_source(payload.source)
        service = IngestionService(db)
        return service.run(
            source=source,
            query=payload.query,
            location=payload.location,
            limit=payload.limit,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Upstream job provider request failed: {exc}",
        ) from exc
