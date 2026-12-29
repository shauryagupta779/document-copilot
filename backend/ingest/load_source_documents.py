"""Load Markdown filings listed in data/markdown/manifest.json into Postgres."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import SourceDocument

MARKDOWN_DIR = Path(__file__).resolve().parents[2] / "data" / "markdown"
SKIP_EXISTING = True

COMPANY_NAMES = {
    "AAPL": "Apple Inc.",
    "AMZN": "Amazon.com, Inc.",
    "GOOGL": "Alphabet Inc.",
    "MSFT": "Microsoft Corporation",
    "NVDA": "NVIDIA Corporation",
}


def _path_under(directory: Path, relative_path: str) -> Path:
    path = (directory / relative_path).resolve()
    if not path.is_relative_to(directory.resolve()):
        raise ValueError(f"Manifest path escapes {directory}: {relative_path}")
    return path


def _parse_date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def _filing_fields(filing: dict[str, Any], markdown_path: Path) -> dict[str, Any]:
    report_date = _parse_date(filing.get("report_date"))
    return {
        "ticker": filing["ticker"],
        "cik": filing["cik"],
        "company_name": COMPANY_NAMES.get(filing["ticker"]),
        "form": filing["form"],
        "filing_date": _parse_date(filing["filing_date"]),
        "report_date": report_date,
        "fiscal_year": report_date.year if report_date else None,
        "accession_number": filing["accession_number"],
        "primary_document": filing["primary_document"],
        "source_url": filing["source_url"],
        "markdown_content": markdown_path.read_text(encoding="utf-8"),
        "ingested_at": datetime.now(UTC),
    }


def load_source_documents() -> dict[str, int]:
    manifest_path = MARKDOWN_DIR / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(
            f"Missing {manifest_path}. Run `uv run data/convert_to_markdown.py` first."
        )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    filings = manifest.get("filings", [])
    if not filings:
        raise ValueError(f"No filings listed in {manifest_path}")

    engine = create_engine(settings.sqlalchemy_database_url, pool_pre_ping=True)
    counts = {"inserted": 0, "skipped": 0, "updated": 0}
    try:
        with Session(engine) as session:
            for filing in filings:
                markdown_path = _path_under(MARKDOWN_DIR, filing["local_path"])
                if not markdown_path.is_file():
                    raise FileNotFoundError(f"Missing Markdown filing: {markdown_path}")

                accession_number = filing["accession_number"]
                existing = session.scalar(
                    select(SourceDocument).where(
                        SourceDocument.accession_number == accession_number
                    )
                )
                if existing and SKIP_EXISTING:
                    print(f"Skipping existing {accession_number}")
                    counts["skipped"] += 1
                    continue

                fields = _filing_fields(filing, markdown_path)
                if existing:
                    print(f"Updating {accession_number}...")
                    for field, value in fields.items():
                        setattr(existing, field, value)
                    counts["updated"] += 1
                else:
                    print(f"Inserting {accession_number}...")
                    session.add(SourceDocument(**fields))
                    counts["inserted"] += 1

            session.commit()
    finally:
        engine.dispose()

    return counts


if __name__ == "__main__":
    result = load_source_documents()
    print(
        "Loaded source documents: "
        f"{result['inserted']} inserted, "
        f"{result['updated']} updated, "
        f"{result['skipped']} skipped"
    )
