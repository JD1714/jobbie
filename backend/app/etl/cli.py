"""Command-line entrypoint to refresh the `dw` Star Schema from `oltp`."""

from app.core.database import SessionLocal
from app.etl.oltp_to_dw import OLTPToDWETL


def main() -> None:
    with SessionLocal() as db:
        summary = OLTPToDWETL(db).run()
    print(summary.model_dump_json(indent=2))


if __name__ == "__main__":
    main()
