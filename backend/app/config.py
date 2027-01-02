from pathlib import Path

from pydantic import computed_field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.database.models.constants import EMBEDDING_DIMENSIONS

_BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    supabase_url: str
    supabase_anon_key: str
    supabase_service_role_key: str
    database_url: str

    gemini_api_key: str
    gemini_chat_model: str = "gemini-3.5-flash-lite"
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_embedding_dimensions: int = EMBEDDING_DIMENSIONS

    retrieval_candidate_k: int = 40
    retrieval_top_k: int = 8
    retrieval_rrf_k: int = 60
    retrieval_fts_config: str = "english"

    allowed_origins: str = "http://localhost:5173"

    @model_validator(mode="after")
    def validate_embedding_dimensions(self) -> "Settings":
        if self.gemini_embedding_dimensions != EMBEDDING_DIMENSIONS:
            raise ValueError(
                "GEMINI_EMBEDDING_DIMENSIONS must match the pgvector column width "
                f"({EMBEDDING_DIMENSIONS}); changing it requires a database migration"
            )
        return self

    @computed_field
    @property
    def sqlalchemy_database_url(self) -> str:
        """Use psycopg 3 with SQLAlchemy for PostgreSQL connections."""
        url = self.database_url
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+psycopg://", 1)
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+psycopg://", 1)
        return url

    @computed_field
    @property
    def cors_origins(self) -> list[str]:
        return [
            origin.strip()
            for origin in self.allowed_origins.split(",")
            if origin.strip()
        ]


settings = Settings()
