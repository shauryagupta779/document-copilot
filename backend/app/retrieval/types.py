from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import BaseModel


class SearchFilters(BaseModel):
    ticker: str | None = None
    fiscal_years: list[int] | None = None
    form: str | None = None


class RetrievedPassage(BaseModel):
    chunk_id: UUID
    document_id: UUID
    chunk_index: int
    text: str
    page: str | None
    section: str | None
    fusion_score: float
    ticker: str
    company_name: str | None
    form: str
    filing_date: date
    fiscal_year: int | None
    accession_number: str


def format_passages_for_agent(passages: list[RetrievedPassage]) -> str:
    if not passages:
        return "No matching filing passages were found."
    return "\n\n".join(
        f"[{item.chunk_id}] {item.ticker} {item.form} FY{item.fiscal_year or 'unknown'} "
        f"page={item.page or 'unknown'} section={item.section or 'unknown'}\n{item.text[:1800]}"
        for item in passages
    )
