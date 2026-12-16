import os
from functools import lru_cache
from typing import Any, Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Application configuration
    app_name: str = "AI Nexus"
    app_version: str = "0.1.0"
    app_env: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Serverless (e.g. Vercel): no long-lived pools, no lifespan, console
    # logging only, client IP from the platform's proxy headers.
    serverless: bool = Field(default_factory=lambda: bool(os.getenv("VERCEL")))

    # Browser origins allowed to call the API (the future frontend).
    # In .env use JSON: CORS_ORIGINS=["http://localhost:3000"]
    cors_origins: list[str] = Field(default_factory=list)

    # Logging configuration
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Database configuration
    database_url: SecretStr
    # Neon requires TLS. Only disable for a local database (e.g. tests).
    database_ssl: bool = True

    # JWT configuration
    # HS256 needs at least 256 bits of key: 32+ random characters.
    jwt_secret_key: SecretStr = Field(min_length=32)
    jwt_algorithm: Literal["HS256"] = "HS256"

    access_token_expire_minutes: int = Field(default=15, gt=0)

    refresh_token_expire_days: int = Field(default=7, gt=0)

    jwt_issuer: str = "ai-nexus"
    jwt_audience: str = "ai-nexus-api"

    # Redis configuration
    redis_url: SecretStr

    redis_socket_timeout: float = Field(
        default=5.0,
        gt=0,
    )

    redis_socket_connect_timeout: float = Field(
        default=5.0,
        gt=0,
    )

    redis_max_connections: int = Field(
        default=10,
        gt=0,
    )

    # Rate limiting (fixed window, per minute)
    rate_limit_enabled: bool = True
    rate_limit_auth_per_minute: int = Field(default=10, gt=0)
    rate_limit_ai_per_minute: int = Field(default=20, gt=0)

    # Caching
    embedding_cache_ttl_seconds: int = Field(default=3600, gt=0)

    # Groq / LLM configuration
    groq_api_key: SecretStr | None = None
    groq_model: str = "openai/gpt-oss-20b"
    groq_timeout_seconds: float = Field(default=30.0, gt=0)
    groq_max_retries: int = Field(default=2, ge=0, le=5)
    llm_max_output_tokens: int = Field(default=1024, gt=0, le=8192)
    llm_temperature: float = Field(default=0.7, ge=0, le=2)
    chat_history_limit: int = Field(default=20, gt=0, le=100)

    # Embeddings / semantic search / RAG
    embeddings_enabled: bool = True
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_cache_dir: str | None = None
    rag_chunk_size: int = Field(default=1000, ge=200, le=4000)
    rag_chunk_overlap: int = Field(default=150, ge=0, le=1000)
    rag_top_k: int = Field(default=5, ge=1, le=20)
    rag_min_similarity: float = Field(default=0.6, ge=0, le=1)
    document_max_chars: int = Field(default=200_000, gt=0)

    # API keys
    api_key_max_per_user: int = Field(default=10, gt=0)

    # OAuth
    # Where the provider sends the user back. Points at the frontend page,
    # which forwards code+state to GET /auth/oauth/{provider}/callback.
    # Register exactly this URL (with the provider name) at GitHub/Google.
    oauth_redirect_url_template: str = "http://localhost:5173/oauth/{provider}/callback"
    # Fernet key used to encrypt provider tokens at rest.
    oauth_token_encryption_key: SecretStr | None = None
    github_client_id: str | None = None
    github_client_secret: SecretStr | None = None
    google_client_id: str | None = None
    google_client_secret: SecretStr | None = None

    model_config = SettingsConfigDict(
        # AI_NEXUS_ENV_FILE lets tests point at a different file.
        env_file=os.getenv("AI_NEXUS_ENV_FILE", ".env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="forbid",
        # Never print secret values (keys, URLs) in configuration errors.
        hide_input_in_errors=True,
    )

    @field_validator(
        "groq_api_key",
        "embedding_cache_dir",
        "oauth_token_encryption_key",
        "github_client_id",
        "github_client_secret",
        "google_client_id",
        "google_client_secret",
        mode="before",
    )
    @classmethod
    def _empty_means_unset(cls, value: Any) -> Any:
        # `GROQ_API_KEY=` in .env should mean "not configured", not "".
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @model_validator(mode="after")
    def _check_rag_overlap(self) -> "Settings":
        if self.rag_chunk_overlap >= self.rag_chunk_size:
            raise ValueError("rag_chunk_overlap must be smaller than rag_chunk_size")

        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
