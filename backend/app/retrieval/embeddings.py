from google import genai
from google.genai import types

from app.config import settings


def embed_query(query: str) -> list[float]:
    client = genai.Client(api_key=settings.gemini_api_key)
    try:
        result = client.models.embed_content(
            model=settings.gemini_embedding_model,
            contents=query,
            config=types.EmbedContentConfig(
                task_type="RETRIEVAL_QUERY",
                output_dimensionality=settings.gemini_embedding_dimensions,
            ),
        )
        embeddings = result.embeddings or []
        if (
            len(embeddings) != 1
            or len(embeddings[0].values or []) != settings.gemini_embedding_dimensions
        ):
            raise ValueError("Gemini returned a query vector with an unexpected shape.")
        return [float(value) for value in embeddings[0].values or []]
    finally:
        client.close()
