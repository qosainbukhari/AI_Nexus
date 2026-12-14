from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Application configuration
    app_name: str = "AI Nexus"
    app_version: str = "0.1.0"
    app_env: Literal["development", "staging", "production"] = "development"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Logging configuration
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Database configuration
    database_url: SecretStr

    # JWT configuration
    jwt_secret_key: SecretStr = Field(min_length=64)
    jwt_algorithm: Literal["HS256"] = "HS256"

    access_token_expire_minutes: int = Field(default=15, gt=0)

    refresh_token_expire_days: int = Field(default=7, gt=0)

    jwt_issuer: str = "ai-nexus"
    jwt_audience: str = "ai-nexus-api"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="forbid",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
