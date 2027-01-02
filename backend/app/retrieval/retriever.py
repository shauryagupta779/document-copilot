from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import settings
from app.database.models import DocumentChunk
from app.database.session import SessionLocal
from app.retrieval.embeddings import embed_query
from app.retrieval.fusion import reciprocal_rank_fusion
from app.retrieval.queries import full_text_search, semantic_search
from app.retrieval.types import RetrievedPassage, SearchFilters


class DocumentRetriever:
    def search(
        self,
        query: str,
        *,
        filters: SearchFilters | None = None,
        top_k: int | None = None,
        candidate_k: int | None = None,
    ) -> list[RetrievedPassage]:
        if not query.strip():
            return []
        vector = embed_query(query)
        with SessionLocal() as session:
            return self.search_with_session(
                session,
                vector,
                query,
                filters=filters,
                top_k=top_k,
                candidate_k=candidate_k,
            )

    def search_with_session(
        self,
        session: Session,
        vector: list[float],
        query: str,
        *,
        filters: SearchFilters | None = None,
        top_k: int | None = None,
        candidate_k: int | None = None,
    ) -> list[RetrievedPassage]:
        candidates = candidate_k or settings.retrieval_candidate_k
        semantic = semantic_search(session, vector, limit=candidates, filters=filters)
        lexical = full_text_search(session, query, limit=candidates, filters=filters)
        ranked = reciprocal_rank_fusion(
            [semantic, lexical], k=settings.retrieval_rrf_k
        )[: top_k or settings.retrieval_top_k]
        if not ranked:
            return []
        ids = [chunk_id for chunk_id, _ in ranked]
        scores = dict(ranked)
        statement = (
            select(DocumentChunk)
            .options(joinedload(DocumentChunk.document))
            .where(DocumentChunk.id.in_(ids))
        )
        rows = {chunk.id: chunk for chunk in session.scalars(statement).unique()}
        results: list[RetrievedPassage] = []
        for chunk_id in ids:
            chunk = rows.get(chunk_id)
            if chunk is None or chunk.document is None:
                continue
            document = chunk.document
            results.append(
                RetrievedPassage(
                    chunk_id=chunk.id,
                    document_id=chunk.document_id,
                    chunk_index=chunk.chunk_index,
                    text=chunk.text,
                    page=chunk.page,
                    section=chunk.section,
                    fusion_score=scores[chunk_id],
                    ticker=document.ticker,
                    company_name=document.company_name,
                    form=document.form,
                    filing_date=document.filing_date,
                    fiscal_year=document.fiscal_year,
                    accession_number=document.accession_number,
                )
            )
        return results
