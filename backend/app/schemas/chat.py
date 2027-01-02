from datetime import datetime
from typing import Literal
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


class CitationContextChunk(BaseModel):
    chunk_id: UUID
    chunk_index: int
    role: str
    text: str
    page: str | None = None
    section: str | None = None


class CitationContextTable(BaseModel):
    table_index: int
    title: str | None
    units: str | None
    markdown: str
    table_data: dict


class CitationContextResponse(BaseModel):
    anchor_chunk_id: UUID
    document_id: UUID
    ticker: str
    company_name: str | None
    form: str
    filing_date: str
    source_url: str
    chunks: list[CitationContextChunk]
    table: CitationContextTable | None = None


class ThreadSummary(BaseModel):
    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime


class ThreadListResponse(BaseModel):
    threads: list[ThreadSummary]


class HistoryMessage(BaseModel):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    citations: list[CitationResponse] = Field(default_factory=list)


class ThreadHistoryResponse(BaseModel):
    thread_id: UUID
    title: str
    messages: list[HistoryMessage]
