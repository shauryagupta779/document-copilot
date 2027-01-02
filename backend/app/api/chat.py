from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from starlette.concurrency import run_in_threadpool

from app.assistant.agent import answer_question
from app.assistant.tools import load_citation_context
from app.auth.dependencies import CurrentUser, get_current_user
from app.database.models import (
    ChatMessage,
    ChatThread,
    MessageCitation,
    MessageRole,
    User,
)
from app.database.session import SessionLocal
from app.grounding.validator import validate_grounded_answer
from app.retrieval.retriever import DocumentRetriever
from app.retrieval.types import RetrievedPassage
from app.schemas.chat import (
    ChatTurnRequest,
    ChatTurnResponse,
    CitationContextResponse,
    CitationResponse,
)

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/citations/{chunk_id}/context", response_model=CitationContextResponse)
async def get_citation_context(
    chunk_id: UUID,
    _user: Annotated[CurrentUser, Depends(get_current_user)],
    radius: Annotated[int, Query(ge=0, le=3)] = 1,
) -> CitationContextResponse:
    context = await run_in_threadpool(load_citation_context, chunk_id, radius=radius)
    if context is None:
        raise HTTPException(
            status_code=404, detail="Citation source passage not found."
        )
    return context


@router.post("/turn", response_model=ChatTurnResponse)
async def create_chat_turn(
    body: ChatTurnRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> ChatTurnResponse:
    passages = await run_in_threadpool(DocumentRetriever().search, body.message)
    answer = await run_in_threadpool(answer_question, body.message, passages)
    validation = await run_in_threadpool(validate_grounded_answer, answer, passages)
    if not validation.ok:
        # One bounded repair attempt. The agent sees the same evidence and a clear
        # contract reminder; invalid output is never sent to the client or stored.
        answer = await run_in_threadpool(
            answer_question,
            body.message
            + "\n\nCorrection required: "
            + (validation.error or "fix citations"),
            passages,
        )
        validation = await run_in_threadpool(validate_grounded_answer, answer, passages)
    if not validation.ok:
        raise HTTPException(
            status_code=502,
            detail="The assistant could not produce a verifiable citation answer.",
        )

    thread_id, citations = await run_in_threadpool(
        _persist_turn,
        user,
        body.thread_id,
        body.message,
        answer.answer,
        answer.citations,
        passages,
    )
    return ChatTurnResponse(
        message=answer.answer,
        thread_id=thread_id,
        insufficient_evidence=answer.insufficient_evidence,
        citations=citations,
    )


def _persist_turn(
    user: CurrentUser,
    requested_thread_id: UUID | None,
    prompt: str,
    answer_text: str,
    model_citations,
    passages: list[RetrievedPassage],
) -> tuple[UUID, list[CitationResponse]]:
    by_id = {passage.chunk_id: passage for passage in passages}
    with SessionLocal() as session:
        db_user = session.get(User, user.id)
        if db_user is None:
            db_user = User(id=user.id, email=user.email)
            session.add(db_user)
            session.flush()

        if requested_thread_id:
            thread = session.scalar(
                select(ChatThread).where(
                    ChatThread.id == requested_thread_id, ChatThread.user_id == user.id
                )
            )
            if thread is None:
                raise HTTPException(status_code=404, detail="Chat thread not found.")
        else:
            thread = ChatThread(
                user_id=user.id, title=prompt.strip()[:120] or "New chat"
            )
            session.add(thread)
            session.flush()

        last_sequence = (
            session.scalar(
                select(func.max(ChatMessage.sequence)).where(
                    ChatMessage.thread_id == thread.id
                )
            )
            or 0
        )
        session.add(
            ChatMessage(
                thread_id=thread.id,
                role=MessageRole.USER,
                content=prompt,
                sequence=last_sequence + 1,
            )
        )
        assistant_message = ChatMessage(
            thread_id=thread.id,
            role=MessageRole.ASSISTANT,
            content=answer_text,
            sequence=last_sequence + 2,
        )
        session.add(assistant_message)
        session.flush()
        response_citations: list[CitationResponse] = []
        for citation in model_citations:
            passage = by_id[citation.chunk_id]
            assistant_message.citations.append(
                MessageCitation(
                    chunk_id=passage.chunk_id,
                    citation_index=citation.citation_index,
                    excerpt=citation.excerpt,
                    ticker=passage.ticker,
                    company_name=passage.company_name,
                    form=passage.form,
                    filing_date=passage.filing_date,
                    page=passage.page,
                    section=passage.section,
                )
            )
            response_citations.append(
                CitationResponse(
                    citation_index=citation.citation_index,
                    chunk_id=passage.chunk_id,
                    ticker=passage.ticker,
                    company_name=passage.company_name,
                    form=passage.form,
                    filing_date=passage.filing_date.isoformat(),
                    fiscal_year=passage.fiscal_year,
                    page=passage.page,
                    section=passage.section,
                    excerpt=citation.excerpt,
                )
            )
        session.commit()
        return thread.id, response_citations
