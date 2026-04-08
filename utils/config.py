from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

from utils.constant import EMBEDDING_VECTOR_DIMENSION


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "LuminaLib"
    debug: bool = False

    database_url: str = Field(
        default="postgresql+asyncpg://lumina:lumina@localhost:5432/luminalib",
        description="Async SQLAlchemy URL",
    )

    jwt_secret: str = "change-me-in-production-use-long-random-string"
    jwt_refresh_secret: str = "change-me-refresh-secret-different-from-access"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_minutes: int = 60 * 24 * 7

    storage_backend: str = "local"
    local_storage_path: str = "/data/storage"

    minio_endpoint_url: str = "http://localhost:9000"
    minio_access_key: str = "minio"
    minio_secret_key: str = "minio123"
    minio_bucket: str = "luminalib"
    minio_region: str = "us-east-1"

    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = "us-east-1"
    aws_bucket: str = "luminalib"
    s3_endpoint_url: str = ""

    llm_backend: str = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "llama3"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    google_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash"

    embedding_backend: str = "ollama"
    embedding_model_openai: str = "text-embedding-3-small"
    embedding_model_ollama: str = "nomic-embed-text"
    embedding_model_gemini: str = "models/text-embedding-004"
    embedding_dimensions: int = EMBEDDING_VECTOR_DIMENSION

    recommend_vector_first: bool = True

    summary_max_chars: int = 12000
    llm_timeout_seconds: float = 120.0


@lru_cache
def get_settings() -> Settings:
    return Settings()
