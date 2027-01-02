from uuid import UUID

from pydantic import BaseModel, Field


class ChatTurnRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10_000)
    thread_id: UUID | None = None


class CitationResponse(BaseModel):
    citation_index: int
    chunk_id: UUID
    ticker: str
    company_name: str | None
    form: str
    filing_date: str
    fiscal_year: int | None
    page: str | None
    section: str | None
    excerpt: str


class ChatTurnResponse(BaseModel):
    message: str
    mode: str = "grounded"
    thread_id: UUID
    citations: list[CitationResponse] = Field(default_factory=list)
    insufficient_evidence: bool = False
