"""Command-line entrypoint for running job ingestion batches."""

import argparse

from app.core.database import SessionLocal
from app.services.ingestion_service import IngestionService, get_job_source


def main() -> None:
    parser = argparse.ArgumentParser(description="Run a Jobbie ingestion batch.")
    parser.add_argument(
        "--source",
        required=True,
        choices=["seed", "remotive", "jsearch"],
        help="Job source adapter to ingest from.",
    )
    parser.add_argument("--query", default=None, help="Optional role/keyword query.")
    parser.add_argument("--location", default=None, help="Optional location filter.")
    parser.add_argument("--limit", type=int, default=25, help="Maximum offers to fetch.")
    args = parser.parse_args()

    source = get_job_source(args.source)
    with SessionLocal() as db:
        service = IngestionService(db)
        summary = service.run(
            source=source,
            query=args.query,
            location=args.location,
            limit=args.limit,
        )

    print(summary.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
