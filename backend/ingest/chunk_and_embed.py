"""Chunk SEC filings with Docling, embed with Gemini, and store in document_chunks."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database.models import (
    DocumentChunk,
    DocumentTable,
    MessageCitation,
    SourceDocument,
)
from app.database.models.constants import EMBEDDING_DIMENSIONS
from ingest.chunking import (
    CHUNK_MAX_TOKEN_BOUND,
    chunk_document,
    html_path_for_accession,
)
from ingest.embeddings import embed_texts


@dataclass(frozen=True, slots=True)
class IngestCounts:
    processed: int = 0
    skipped: int = 0
    chunks_written: int = 0


def _filing_metadata(document: SourceDocument) -> dict[str, str | int | None]:
    return {
        "ticker": document.ticker,
        "cik": document.cik,
        "company_name": document.company_name,
        "form": document.form,
        "filing_date": document.filing_date.isoformat(),
        "report_date": document.report_date.isoformat()
        if document.report_date
        else None,
        "fiscal_year": document.fiscal_year,
        "accession_number": document.accession_number,
        "primary_document": document.primary_document,
        "source_url": document.source_url,
    }


def _existing_chunk_indexes(session: Session, document_id: UUID) -> set[int]:
    return set(
        session.scalars(
            select(DocumentChunk.chunk_index).where(
                DocumentChunk.document_id == document_id
            )
        ).all()
    )


def _delete_document_chunks(session: Session, document_id: UUID) -> None:
    chunk_ids = select(DocumentChunk.id).where(DocumentChunk.document_id == document_id)
    session.execute(
        delete(MessageCitation).where(MessageCitation.chunk_id.in_(chunk_ids))
    )
    session.execute(
        delete(DocumentChunk).where(DocumentChunk.document_id == document_id)
    )
    session.execute(
        delete(DocumentTable).where(DocumentTable.document_id == document_id)
    )


def _ensure_document_tables(
    session: Session,
    document_id: UUID,
    records: list,
) -> dict[int, str]:
    tables_by_index: dict[int, dict] = {}
    for record in records:
        metadata = record.chunk_metadata
        table_data = metadata.get("table")
        table_index = metadata.get("table_index")
        if (
            metadata.get("chunk_kind") == "table_row"
            and isinstance(table_data, dict)
            and isinstance(table_index, int)
        ):
            tables_by_index.setdefault(table_index, table_data)

    if not tables_by_index:
        return {}

    existing = {
        table_index: str(table_id)
        for table_index, table_id in session.execute(
            select(DocumentTable.table_index, DocumentTable.id).where(
                DocumentTable.document_id == document_id
            )
        )
    }
    for table_index, table_data in tables_by_index.items():
        if table_index in existing:
            continue
        row = DocumentTable(
            document_id=document_id,
            table_index=table_index,
            title=table_data.get("title"),
            units=table_data.get("units"),
            markdown=table_data["markdown"],
            table_data=table_data,
            source_html_hash=table_data["source_html_hash"],
        )
        session.add(row)
        session.flush()
        existing[table_index] = str(row.id)
    return existing


def ingest_document(
    session: Session,
    document: SourceDocument,
    *,
    max_chunks: int | None = None,
    target_chunk_index: int | None = None,
    dry_run: bool = False,
    force: bool = False,
) -> int:
    if force and not dry_run:
        _delete_document_chunks(session, document.id)

    html_path = html_path_for_accession(document.accession_number)
    print(f"Chunking {document.accession_number} from {html_path.name}...")
    records = chunk_document(
        html_path,
        _filing_metadata(document),
        max_chunks=max_chunks,
        target_chunk_index=target_chunk_index,
    )
    if not records:
        print("  No chunks produced")
        return 0

    existing = set() if force else _existing_chunk_indexes(session, document.id)
    pending_records = [
        record for record in records if record.chunk_index not in existing
    ]
    print(
        f"  {len(records)} chunk(s) prepared; {len(pending_records)} need embeddings; "
        f"max conservative token bound={max(record.token_count for record in records)} "
        f"/ {CHUNK_MAX_TOKEN_BOUND} bytes"
    )
    sample = records[0]
    print(f"  sample page={sample.page!r}, section={sample.section!r}")
    if dry_run:
        print(f"  sample preview={sample.text[:180]!r}")
        return len(pending_records)
    if not pending_records:
        if any(
            record.chunk_metadata.get("chunk_kind") == "table_row" for record in records
        ):
            _ensure_document_tables(session, document.id, records)
            session.commit()
        print("  All prepared chunk indexes already exist")
        return 0

    vectors = embed_texts([record.text for record in pending_records])
    if len(vectors) != len(pending_records):
        raise ValueError("Gemini vector count does not match pending chunk count")

    table_ids = _ensure_document_tables(session, document.id, records)
    for record, embedding in zip(pending_records, vectors, strict=True):
        if len(embedding) != EMBEDDING_DIMENSIONS:
            raise ValueError(
                f"Expected {EMBEDDING_DIMENSIONS} dimensions, got {len(embedding)}"
            )
        metadata = dict(record.chunk_metadata)
        table_index = metadata.get("table_index")
        metadata.pop("table", None)
        if isinstance(table_index, int) and table_index in table_ids:
            metadata["table_id"] = table_ids[table_index]
        session.add(
            DocumentChunk(
                document_id=document.id,
                chunk_index=record.chunk_index,
                page=record.page,
                section=record.section,
                text=record.text,
                embedding=embedding,
                token_count=record.token_count,
                chunk_metadata=metadata,
            )
        )
    session.commit()
    print(f"  Wrote {len(pending_records)} chunk(s) to document_chunks")
    return len(pending_records)


def ingest_accessions(
    accessions: list[str],
    *,
    max_chunks: int | None = None,
    target_chunk_index: int | None = None,
    dry_run: bool = False,
    force: bool = False,
) -> IngestCounts:
    from sqlalchemy import create_engine

    engine = create_engine(settings.sqlalchemy_database_url, pool_pre_ping=True)
    counts = IngestCounts()
    try:
        with Session(engine) as session:
            for accession in accessions:
                document = session.scalar(
                    select(SourceDocument).where(
                        SourceDocument.accession_number == accession
                    )
                )
                if document is None:
                    raise ValueError(
                        f"No source_document for accession {accession}; run "
                        "`uv run python -m ingest.load_source_documents` first."
                    )
                written = ingest_document(
                    session,
                    document,
                    max_chunks=max_chunks,
                    target_chunk_index=target_chunk_index,
                    dry_run=dry_run,
                    force=force,
                )
                counts = IngestCounts(
                    processed=counts.processed + 1,
                    skipped=counts.skipped + int(written == 0),
                    chunks_written=counts.chunks_written + written,
                )
    finally:
        engine.dispose()
    return counts


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument(
        "--accession", help="Process one filing by SEC accession number"
    )
    target.add_argument(
        "--all", action="store_true", help="Process every manifest filing"
    )
    parser.add_argument(
        "--max-chunks", type=int, help="Limit chunks per document for a smoke run"
    )
    parser.add_argument(
        "--chunk-index", type=int, help="Select one stable chunk index for inspection"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="Chunk without Gemini or database writes"
    )
    parser.add_argument(
        "--force", action="store_true", help="Delete existing chunks before rebuilding"
    )
    return parser


def main() -> None:
    args = _build_parser().parse_args()
    if args.max_chunks is not None and args.max_chunks < 1:
        raise SystemExit("--max-chunks must be at least 1")
    if args.chunk_index is not None and args.chunk_index < 0:
        raise SystemExit("--chunk-index cannot be negative")
    if args.chunk_index is not None and args.all:
        raise SystemExit("--chunk-index can only be used with --accession")
    if args.all:
        from ingest.chunking import iter_all_html_paths

        accessions = [accession for accession, _ in iter_all_html_paths()]
    else:
        accessions = [args.accession]

    result = ingest_accessions(
        accessions,
        max_chunks=args.max_chunks,
        target_chunk_index=args.chunk_index,
        dry_run=args.dry_run,
        force=args.force,
    )
    print(
        f"Done: {result.processed} document(s), {result.skipped} with no new chunks, "
        f"{result.chunks_written} chunk(s) written"
    )


if __name__ == "__main__":
    main()
