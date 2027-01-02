"""Gemini embeddings for retrieval-ready document chunks."""

from __future__ import annotations

import re
import time

from google import genai
from google.genai import types
from google.genai.errors import APIError

from app.config import settings
from app.database.models.constants import EMBEDDING_DIMENSIONS

EMBED_BATCH_SIZE = 16
MAX_RATE_LIMIT_RETRIES = 8
MIN_REQUEST_INTERVAL_SECONDS = 0.75


def _retry_after_seconds(error: APIError, attempt: int) -> float:
    response_details = error.details if isinstance(error.details, dict) else {}
    error_body = response_details.get("error", response_details)
    details = error_body.get("details", []) if isinstance(error_body, dict) else []
    for detail in details:
        if not isinstance(detail, dict) or not detail.get("@type", "").endswith(
            "RetryInfo"
        ):
            continue
        retry_delay = detail.get("retryDelay", "")
        match = re.fullmatch(r"(\d+(?:\.\d+)?)s", retry_delay)
        if match:
            return float(match.group(1)) + 0.5
    return min(2**attempt, 60)


def embed_texts(
    texts: list[str], *, batch_size: int = EMBED_BATCH_SIZE
) -> list[list[float]]:
    if not texts:
        return []
    if batch_size < 1:
        raise ValueError("batch_size must be greater than zero")

    vectors: list[list[float]] = []
    client = genai.Client(api_key=settings.gemini_api_key)
    next_request_at = 0.0
    try:
        for start in range(0, len(texts), batch_size):
            for attempt in range(MAX_RATE_LIMIT_RETRIES + 1):
                wait = next_request_at - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                try:
                    response = client.models.embed_content(
                        model=settings.gemini_embedding_model,
                        contents=texts[start : start + batch_size],
                        config=types.EmbedContentConfig(
                            task_type="RETRIEVAL_DOCUMENT",
                            output_dimensionality=EMBEDDING_DIMENSIONS,
                        ),
                    )
                    next_request_at = time.monotonic() + MIN_REQUEST_INTERVAL_SECONDS
                    break
                except APIError as error:
                    if error.code != 429 or attempt >= MAX_RATE_LIMIT_RETRIES:
                        raise
                    delay = _retry_after_seconds(error, attempt)
                    print(
                        "Gemini rate limit reached; waiting "
                        f"{delay:.1f}s before retry {attempt + 1}/{MAX_RATE_LIMIT_RETRIES}..."
                    )
                    time.sleep(delay)

            embeddings = response.embeddings or []
            expected_count = min(batch_size, len(texts) - start)
            if len(embeddings) != expected_count:
                raise ValueError(
                    f"Gemini returned {len(embeddings)} vectors for {expected_count} inputs"
                )
            for item in embeddings:
                values = item.values or []
                if len(values) != EMBEDDING_DIMENSIONS:
                    raise ValueError(
                        "Expected a Gemini embedding with "
                        f"{EMBEDDING_DIMENSIONS} dimensions, got {len(values)}"
                    )
                vectors.append([float(value) for value in values])
    finally:
        client.close()

    return vectors
