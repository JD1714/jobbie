"""FastAPI application entrypoint."""

from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.v1.etl import router as etl_router
from app.api.v1.ingestion import router as ingestion_router
from app.core.config import get_settings
from app.core.database import get_db

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="0.3.0",
    debug=settings.app_debug,
)
app.include_router(ingestion_router)
app.include_router(etl_router)


@app.get("/health", tags=["system"])
def health_check(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """Verify API availability and live PostgreSQL connectivity."""
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Database unavailable: {exc}") from exc

    return {
        "status": "ok",
        "environment": settings.app_env,
        "database": "connected",
    }
