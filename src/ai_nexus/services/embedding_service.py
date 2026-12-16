import hashlib
import logging
from collections.abc import Sequence

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import ServiceUnavailableException
from ai_nexus.providers.embeddings import EmbeddingProvider
from ai_nexus.repositories.cache_repository import CacheRepository

logger = logging.getLogger(__name__)


class EmbeddingService:
    """Embeddings with a Redis cache for repeated search queries (Stage 10.11).

    Embedding a query costs ~10-50 ms of CPU; users often repeat searches,
    so caching the vector for an hour is a cheap, safe win. The cache key is
    a hash of model + text, so it never stores the query in readable form.
    """

    def __init__(
        self,
        provider: EmbeddingProvider,
        cache: CacheRepository | None = None,
    ):
        self.provider = provider
        self.cache = cache

    @property
    def model_name(self) -> str:
        return self.provider.model_name

    def _cache_key(self, text: str) -> str:
        digest = hashlib.sha256(
            f"{self.provider.model_name}\n{text}".encode("utf-8")
        ).hexdigest()
        return f"embedding:query:{digest}"

    async def embed_query(self, text: str) -> list[float]:
        key = self._cache_key(text)

        if self.cache is not None:
            cached = await self.cache.get_json(key)
            if isinstance(cached, list) and len(cached) == self.provider.dimensions:
                return [float(value) for value in cached]

        try:
            vector = await self.provider.embed_query(text)
        except Exception as exc:
            logger.exception("Query embedding failed")
            raise ServiceUnavailableException(
                "Semantic search is temporarily unavailable"
            ) from exc

        if self.cache is not None:
            await self.cache.set_json(
                key, vector, ttl=get_settings().embedding_cache_ttl_seconds
            )

        return vector

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        try:
            return await self.provider.embed_documents(texts)
        except Exception as exc:
            logger.exception("Document embedding failed")
            raise ServiceUnavailableException(
                "Document processing is temporarily unavailable"
            ) from exc

    async def try_embed_documents(
        self,
        texts: Sequence[str],
    ) -> list[list[float]] | None:
        """Best effort: used for chat messages, where a failed embedding must
        not fail the chat itself."""
        try:
            return await self.provider.embed_documents(texts)
        except Exception:
            logger.warning("Message embedding failed; continuing without it")
            return None
