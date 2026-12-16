from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import ServiceUnavailableException
from ai_nexus.core.lifespan import create_embedding_provider, create_llm_provider
from ai_nexus.dependencies.redis import get_redis
from ai_nexus.providers.embeddings import EmbeddingProvider
from ai_nexus.providers.llm import LLMProvider
from ai_nexus.repositories.cache_repository import CacheRepository
from ai_nexus.services.embedding_service import EmbeddingService

# Serverless: the embedding model is loaded once per warm instance and reused.
_serverless_embeddings: EmbeddingProvider | None = None


async def get_llm_provider(request: Request) -> AsyncIterator[LLMProvider]:
    if get_settings().serverless:
        provider = create_llm_provider()
        if provider is None:
            raise ServiceUnavailableException("AI chat is not configured")
        try:
            yield provider
        finally:
            await provider.close()
        return

    existing: LLMProvider | None = getattr(request.app.state, "llm", None)

    if existing is None:
        raise ServiceUnavailableException("AI chat is not configured")

    yield existing


def _embedding_provider(request: Request) -> EmbeddingProvider | None:
    global _serverless_embeddings

    if get_settings().serverless:
        if _serverless_embeddings is None:
            _serverless_embeddings = create_embedding_provider()
        return _serverless_embeddings

    return getattr(request.app.state, "embeddings", None)


async def get_optional_embedding_service(
    request: Request,
    redis: Annotated[Redis, Depends(get_redis)],
) -> EmbeddingService | None:
    """Embedding service with the Redis query cache, or None if disabled."""
    provider = _embedding_provider(request)

    if provider is None:
        return None

    return EmbeddingService(provider, CacheRepository(redis))
