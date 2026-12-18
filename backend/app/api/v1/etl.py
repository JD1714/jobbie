"""ETL API endpoints for refreshing the analytical Data Warehouse."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.etl.oltp_to_dw import ETLSummary, OLTPToDWETL

router = APIRouter(prefix="/api/v1/etl", tags=["etl"])


@router.post("/run", response_model=ETLSummary)
def run_etl(db: Annotated[Session, Depends(get_db)]) -> ETLSummary:
    """Trigger an idempotent OLTP -> DW Star Schema refresh."""
    return OLTPToDWETL(db).run()
