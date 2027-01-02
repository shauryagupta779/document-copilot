from __future__ import annotations

from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.retrieval.types import SearchFilters


def _where(filters: SearchFilters | None) -> tuple[str, dict[str, object]]:
    clauses: list[str] = []
    values: dict[str, object] = {}
    if filters:
        if filters.ticker:
            clauses.append("sd.ticker = :ticker")
            values["ticker"] = filters.ticker.upper()
        if filters.form:
            clauses.append("sd.form = :form")
            values["form"] = filters.form.upper()
        if filters.fiscal_years:
            clauses.append("sd.fiscal_year = ANY(:fiscal_years)")
            values["fiscal_years"] = filters.fiscal_years
    return (" AND " + " AND ".join(clauses) if clauses else ""), values


def semantic_search(
    session: Session, vector: list[float], *, limit: int, filters: SearchFilters | None
) -> list[UUID]:
    where, values = _where(filters)
    rows = session.execute(
        text(f"""
        SELECT dc.id FROM document_chunks dc
        JOIN source_documents sd ON sd.id = dc.document_id
        WHERE dc.embedding IS NOT NULL {where}
        ORDER BY dc.embedding <=> CAST(:vector AS vector)
        LIMIT :limit
    """),
        {"vector": "[" + ",".join(map(str, vector)) + "]", "limit": limit, **values},
    ).scalars()
    return list(rows)


def _fts_terms(query: str) -> str:
    # plainto_tsquery ANDs terms; remove question glue to avoid making natural
    # language questions unnecessarily restrictive for filing text.
    ignored = {
        "a",
        "an",
        "and",
        "are",
        "as",
        "at",
        "be",
        "between",
        "by",
        "did",
        "do",
        "for",
        "from",
        "how",
        "in",
        "into",
        "is",
        "it",
        "of",
        "on",
        "or",
        "that",
        "the",
        "their",
        "this",
        "to",
        "was",
        "were",
        "what",
        "when",
        "where",
        "which",
        "who",
        "with",
        "would",
        "describe",
        "describes",
        "reported",
        "filing",
        "filings",
    }
    words = [
        word
        for word in query.split()
        if word.casefold().strip(".,?!:;()") not in ignored
    ]
    return " ".join(words[:8]) or query


def full_text_search(
    session: Session, query: str, *, limit: int, filters: SearchFilters | None
) -> list[UUID]:
    where, values = _where(filters)
    config = settings.retrieval_fts_config
    if config not in {"english", "simple"}:
        raise ValueError("RETRIEVAL_FTS_CONFIG must be english or simple")
    rows = session.execute(
        text(f"""
        SELECT dc.id FROM document_chunks dc
        JOIN source_documents sd ON sd.id = dc.document_id,
             plainto_tsquery('{config}', :query) q
        WHERE dc.search_vector @@ q {where}
        ORDER BY ts_rank_cd(dc.search_vector, q) DESC, dc.id
        LIMIT :limit
    """),
        {"query": _fts_terms(query), "limit": limit, **values},
    ).scalars()
    return list(rows)
