import json
import re
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from fastapi.responses import StreamingResponse
from google.genai.errors import APIError
from pydantic_ai.exceptions import AgentRunError
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import selectinload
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
    HistoryMessage,
    ThreadHistoryResponse,
    ThreadListResponse,
    ThreadSummary,
)

router = APIRouter(prefix="/chat", tags=["chat"])


@router.get("/threads", response_model=ThreadListResponse)
async def list_chat_threads(
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> ThreadListResponse:
    return await run_in_threadpool(_list_chat_threads, user.id)


@router.get("/threads/{thread_id}", response_model=ThreadHistoryResponse)
async def get_chat_thread(
    thread_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> ThreadHistoryResponse:
    history = await run_in_threadpool(_load_chat_thread, thread_id, user.id)
    if history is None:
        raise HTTPException(status_code=404, detail="Chat thread not found.")
    return history


@router.delete("/threads/{thread_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_chat_thread(
    thread_id: UUID,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> Response:
    deleted = await run_in_threadpool(_delete_chat_thread, thread_id, user.id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Chat thread not found.")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def _list_chat_threads(user_id: UUID) -> ThreadListResponse:
    with SessionLocal() as session:
        threads = session.scalars(
            select(ChatThread)
            .where(ChatThread.user_id == user_id)
            .order_by(ChatThread.updated_at.desc())
        ).all()
        return ThreadListResponse(
            threads=[
                ThreadSummary(
                    id=thread.id,
                    title=thread.title,
                    created_at=thread.created_at,
                    updated_at=thread.updated_at,
                )
                for thread in threads
            ]
        )


def _load_chat_thread(thread_id: UUID, user_id: UUID) -> ThreadHistoryResponse | None:
    with SessionLocal() as session:
        thread = session.scalar(
            select(ChatThread).where(
                ChatThread.id == thread_id,
                ChatThread.user_id == user_id,
            )
        )
        if thread is None:
            return None
        messages = session.scalars(
            select(ChatMessage)
            .options(selectinload(ChatMessage.citations))
            .where(ChatMessage.thread_id == thread.id)
            .order_by(ChatMessage.sequence)
        ).all()
        return ThreadHistoryResponse(
            thread_id=thread.id,
            title=thread.title,
            messages=[
                HistoryMessage(
                    id=message.id,
                    role=message.role.value,
                    content=message.content or "",
                    citations=[
                        CitationResponse(
                            citation_index=citation.citation_index,
                            chunk_id=citation.chunk_id,
                            ticker=citation.ticker,
                            company_name=citation.company_name,
                            form=citation.form,
                            filing_date=citation.filing_date.isoformat(),
                            fiscal_year=None,
                            page=citation.page,
                            section=citation.section,
                            excerpt=citation.excerpt,
                        )
                        for citation in message.citations
                    ],
                )
                for message in messages
                if message.role in (MessageRole.USER, MessageRole.ASSISTANT)
            ],
        )


def _delete_chat_thread(thread_id: UUID, user_id: UUID) -> bool:
    with SessionLocal() as session:
        thread = session.scalar(
            select(ChatThread).where(
                ChatThread.id == thread_id,
                ChatThread.user_id == user_id,
            )
        )
        if thread is None:
            return False
        session.delete(thread)
        session.commit()
        return True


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
    if body.thread_id and not await run_in_threadpool(
        _thread_owned_by_user, body.thread_id, user.id
    ):
        raise HTTPException(status_code=404, detail="Chat thread not found.")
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


@router.post("/stream")
async def stream_chat_turn(
    body: ChatTurnRequest,
    user: Annotated[CurrentUser, Depends(get_current_user)],
) -> StreamingResponse:
    if body.thread_id and not await run_in_threadpool(
        _thread_owned_by_user, body.thread_id, user.id
    ):
        raise HTTPException(status_code=404, detail="Chat thread not found.")
    return StreamingResponse(
        _stream_chat_turn(body, user),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


async def _stream_chat_turn(
    body: ChatTurnRequest,
    user: CurrentUser,
) -> AsyncIterator[str]:
    yield _sse({"type": "status", "message": "Searching filing passages…"})
    try:
        passages = await run_in_threadpool(DocumentRetriever().search, body.message)
        yield _sse({"type": "status", "message": "Drafting a source-grounded answer…"})
        answer = await run_in_threadpool(answer_question, body.message, passages)
        yield _sse(
            {"type": "status", "message": "Checking citations against the filings…"}
        )
        validation = await run_in_threadpool(validate_grounded_answer, answer, passages)
        if not validation.ok:
            yield _sse(
                {"type": "status", "message": "Repairing an unsupported citation…"}
            )
            answer = await run_in_threadpool(
                answer_question,
                body.message
                + "\n\nCorrection required: "
                + (validation.error or "fix citations"),
                passages,
            )
            validation = await run_in_threadpool(
                validate_grounded_answer, answer, passages
            )
        if not validation.ok:
            yield _sse(
                {
                    "type": "error",
                    "message": "The assistant could not produce a verifiable citation answer.",
                }
            )
            return

        thread_id, citations = await run_in_threadpool(
            _persist_turn,
            user,
            body.thread_id,
            body.message,
            answer.answer,
            answer.citations,
            passages,
        )
    except (AgentRunError, APIError, SQLAlchemyError, HTTPException):
        yield _sse(
            {
                "type": "error",
                "message": "The research turn could not be completed. Please try again.",
            }
        )
        return

    yield _sse({"type": "start", "thread_id": str(thread_id)})
    for match in re.finditer(r"\S+\s*", answer.answer):
        yield _sse({"type": "text_delta", "delta": match.group(0)})
    yield _sse(
        {
            "type": "citations",
            "citations": [citation.model_dump(mode="json") for citation in citations],
            "insufficient_evidence": answer.insufficient_evidence,
        }
    )
    yield _sse({"type": "finish"})


def _sse(payload: dict[str, object]) -> str:
    return f"data: {json.dumps(payload, separators=(',', ':'), default=str)}\n\n"


def _thread_owned_by_user(thread_id: UUID, user_id: UUID) -> bool:
    with SessionLocal() as session:
        return (
            session.scalar(
                select(ChatThread.id).where(
                    ChatThread.id == thread_id,
                    ChatThread.user_id == user_id,
                )
            )
            is not None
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
                select(ChatThread)
                .where(
                    ChatThread.id == requested_thread_id,
                    ChatThread.user_id == user.id,
                )
                .with_for_update()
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
        thread.updated_at = datetime.now(UTC)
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
