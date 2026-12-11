"""Concrete JobSource adapters."""

from app.ingestion.adapters.jsearch import JSearchAdapter
from app.ingestion.adapters.remotive import RemotiveAdapter
from app.ingestion.adapters.seed import SeedDatasetAdapter

__all__ = ["JSearchAdapter", "RemotiveAdapter", "SeedDatasetAdapter"]
