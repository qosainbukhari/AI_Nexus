import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy import text

from ai_nexus.core.config import get_settings
from ai_nexus.db.base import EMBEDDING_DIMENSIONS
from ai_nexus.db.database import engine
from ai_nexus.db.redis import create_redis_client
from ai_nexus.providers.embeddings import FastEmbedProvider
from ai_nexus.providers.groq_provider import GroqProvider
from ai_nexus.providers.llm import LLMProvider

logger = logging.getLogger(__name__)


def create_llm_provider() -> LLMProvider | None:
    settings = get_settings()

    if settings.groq_api_key is None:
        logger.warning("GROQ_API_KEY not set: AI chat endpoints will return 503")
        return None

    return GroqProvider(
        api_key=settings.groq_api_key.get_secret_value(),
        model=settings.groq_model,
        timeout_seconds=settings.groq_timeout_seconds,
        max_retries=settings.groq_max_retries,
    )


def create_embedding_provider() -> FastEmbedProvider | None:
    settings = get_settings()

    if not settings.embeddings_enabled:
        logger.warning("Embeddings disabled: documents and search unavailable")
        return None

    # The model itself is loaded lazily on first use.
    return FastEmbedProvider(
        model_name=settings.embedding_model,
        dimensions=EMBEDDING_DIMENSIONS,
        cache_dir=settings.embedding_cache_dir,
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    if get_settings().serverless:
        # Clients are created per request (see dependencies/).
        yield
        return

    redis_client = create_redis_client()
    llm = create_llm_provider()

    try:
        # PostgreSQL warm-up
        async with asyncio.timeout(15):
            async with engine.connect() as connection:
                await connection.execute(text("SELECT 1"))

        logger.info("PostgreSQL connection established")

        # Redis initialization
        await redis_client.ping()

        app.state.redis = redis_client

        logger.info("Redis connection established")

        app.state.llm = llm
        app.state.embeddings = create_embedding_provider()

        yield

    finally:
        try:
            if llm is not None:
                await llm.close()

            await redis_client.aclose()
            logger.info("Redis connection closed")

        finally:
            await engine.dispose()
            logger.info("Database engine disposed")
