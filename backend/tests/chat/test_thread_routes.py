from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from app.api.chat import _stream_chat_turn, create_chat_turn, list_chat_threads
from app.assistant.outputs import GroundedAnswer
from app.auth.dependencies import CurrentUser
from app.grounding.validator import ValidationResult
from app.schemas.chat import (
    ChatTurnRequest,
    ThreadListResponse,
    ThreadSummary,
)


async def _run_inline(function, *args, **kwargs):
    return function(*args, **kwargs)


def test_list_threads_returns_thread_summaries() -> None:
    user = CurrentUser(id=uuid.uuid4(), email="analyst@example.com")
    thread = ThreadSummary(
        id=uuid.uuid4(),
        title="Revenue mix",
        created_at=datetime(2026, 6, 1, tzinfo=UTC),
        updated_at=datetime(2026, 6, 2, tzinfo=UTC),
    )
    with (
        patch(
            "app.api.chat._list_chat_threads",
            return_value=ThreadListResponse(threads=[thread]),
        ),
        patch("app.api.chat.run_in_threadpool", new=_run_inline),
    ):
        response = asyncio.run(list_chat_threads(user))

    assert response.threads == [thread]


def test_unowned_thread_is_rejected_before_retrieval() -> None:
    user = CurrentUser(id=uuid.uuid4(), email="analyst@example.com")
    thread_id = uuid.uuid4()
    with (
        patch("app.api.chat._thread_owned_by_user", return_value=False),
        patch("app.api.chat.DocumentRetriever.search") as search,
        patch("app.api.chat.run_in_threadpool", new=_run_inline),
        pytest.raises(HTTPException) as result,
    ):
        asyncio.run(
            create_chat_turn(
                ChatTurnRequest(
                    message="What changed in revenue?",
                    thread_id=thread_id,
                ),
                user,
            )
        )

    assert result.value.status_code == 404
    search.assert_not_called()


def test_stream_emits_status_answer_citations_and_finish() -> None:
    user = CurrentUser(id=uuid.uuid4(), email="analyst@example.com")
    thread_id = uuid.uuid4()
    answer = GroundedAnswer(
        answer="No matching filing evidence.", insufficient_evidence=True
    )

    async def collect() -> list[str]:
        with (
            patch("app.api.chat.run_in_threadpool", new=_run_inline),
            patch("app.api.chat.DocumentRetriever.search", return_value=[]),
            patch("app.api.chat.answer_question", return_value=answer),
            patch(
                "app.api.chat.validate_grounded_answer",
                return_value=ValidationResult(ok=True),
            ),
            patch("app.api.chat._persist_turn", return_value=(thread_id, [])),
        ):
            return [
                event
                async for event in _stream_chat_turn(
                    ChatTurnRequest(message="Question?"), user
                )
            ]

    events = asyncio.run(collect())
    assert '"type":"status"' in events[0]
    assert any('"type":"start"' in event for event in events)
    assert any('"type":"text_delta"' in event for event in events)
    assert any('"type":"citations"' in event for event in events)
    assert '"type":"finish"' in events[-1]
