"""Gemini embeddings for retrieval-ready document chunks."""

from __future__ import annotations

from google import genai
from google.genai import types

from app.config import settings
from app.database.models.constants import EMBEDDING_DIMENSIONS

EMBED_BATCH_SIZE = 16


def embed_texts(texts: list[str], *, batch_size: int = EMBED_BATCH_SIZE) -> list[list[float]]:
    if not texts:
        return []
    if batch_size < 1:
        raise ValueError("batch_size must be greater than zero")

    vectors: list[list[float]] = []
    client = genai.Client(api_key=settings.gemini_api_key)
    try:
        for start in range(0, len(texts), batch_size):
            response = client.models.embed_content(
                model=settings.gemini_embedding_model,
                contents=texts[start : start + batch_size],
                config=types.EmbedContentConfig(
                    task_type="RETRIEVAL_DOCUMENT",
                    output_dimensionality=EMBEDDING_DIMENSIONS,
                ),
            )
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
