"""Read source passages and neighboring filing context for citations."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.database.models import DocumentChunk, DocumentTable
from app.database.session import SessionLocal
from app.schemas.chat import (
    CitationContextChunk,
    CitationContextResponse,
    CitationContextTable,
)


def load_citation_context(
    chunk_id: UUID,
    *,
    radius: int = 1,
) -> CitationContextResponse | None:
    """Return a cited chunk, nearby chunks, and filing metadata."""
    if not 0 <= radius <= 3:
        raise ValueError("Citation context radius must be between 0 and 3.")

    with SessionLocal() as session:
        anchor = session.scalar(
            select(DocumentChunk)
            .options(joinedload(DocumentChunk.document))
            .where(DocumentChunk.id == chunk_id)
        )
        if anchor is None or anchor.document is None:
            return None

        lower = max(0, anchor.chunk_index - radius)
        upper = anchor.chunk_index + radius
        chunks = session.scalars(
            select(DocumentChunk)
            .where(
                DocumentChunk.document_id == anchor.document_id,
                DocumentChunk.chunk_index.between(lower, upper),
            )
            .order_by(DocumentChunk.chunk_index)
        ).all()
        document = anchor.document
        table_context = None
        table_id = (anchor.chunk_metadata or {}).get("table_id")
        if table_id:
            table = session.get(DocumentTable, UUID(str(table_id)))
            if table is not None:
                table_context = CitationContextTable(
                    table_index=table.table_index,
                    title=table.title,
                    units=table.units,
                    markdown=table.markdown,
                    table_data=table.table_data,
                )
        return CitationContextResponse(
            anchor_chunk_id=anchor.id,
            document_id=anchor.document_id,
            ticker=document.ticker,
            company_name=document.company_name,
            form=document.form,
            filing_date=document.filing_date.isoformat(),
            source_url=document.source_url,
            table=table_context,
            chunks=[
                CitationContextChunk(
                    chunk_id=chunk.id,
                    chunk_index=chunk.chunk_index,
                    role=(
                        "anchor"
                        if chunk.id == anchor.id
                        else "previous"
                        if chunk.chunk_index < anchor.chunk_index
                        else "next"
                    ),
                    text=chunk.text,
                    page=chunk.page,
                    section=chunk.section,
                )
                for chunk in chunks
            ],
        )
