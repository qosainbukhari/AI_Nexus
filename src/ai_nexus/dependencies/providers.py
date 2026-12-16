from fastapi import Request

from ai_nexus.core.exceptions import ServiceUnavailableException
from ai_nexus.providers.embeddings import EmbeddingProvider
from ai_nexus.providers.llm import LLMProvider
from ai_nexus.repositories.cache_repository import CacheRepository
from ai_nexus.services.embedding_service import EmbeddingService


async def get_llm_provider(request: Request) -> LLMProvider:
    provider: LLMProvider | None = getattr(request.app.state, "llm", None)

    if provider is None:
        raise ServiceUnavailableException("AI chat is not configured")

    return provider


async def get_embedding_provider(request: Request) -> EmbeddingProvider:
    provider: EmbeddingProvider | None = getattr(request.app.state, "embeddings", None)

    if provider is None:
        raise ServiceUnavailableException("Embeddings are not enabled")

    return provider


async def get_optional_embedding_service(
    request: Request,
) -> EmbeddingService | None:
    """Embedding service with the Redis query cache, or None if disabled."""
    provider: EmbeddingProvider | None = getattr(request.app.state, "embeddings", None)

    if provider is None:
        return None

    redis = getattr(request.app.state, "redis", None)

    return EmbeddingService(
        provider,
        CacheRepository(redis) if redis is not None else None,
    )
