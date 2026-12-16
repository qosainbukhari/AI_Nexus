"""Text embeddings computed locally on the CPU with fastembed (ONNX).

Why local: Groq has no embeddings endpoint, and a small local model
(BAAI/bge-small-en-v1.5, 384 dimensions, ~130 MB) is free, needs no GPU and no
extra API key. The model is downloaded on first use and loaded lazily so the
API starts fast and runs even when embeddings are disabled.
"""

import logging
import threading
from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

from starlette.concurrency import run_in_threadpool

if TYPE_CHECKING:
    from fastembed import TextEmbedding

logger = logging.getLogger(__name__)

# Small batches keep peak memory low (free hosts have ~512 MB RAM).
EMBED_BATCH_SIZE = 16


class EmbeddingProvider(Protocol):
    model_name: str
    dimensions: int

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    async def embed_query(self, text: str) -> list[float]: ...


class FastEmbedProvider:
    def __init__(
        self,
        model_name: str,
        dimensions: int,
        cache_dir: str | None = None,
    ):
        self.model_name = model_name
        self.dimensions = dimensions
        self._cache_dir = cache_dir
        self._model: "TextEmbedding | None" = None
        self._lock = threading.Lock()

    def _get_model(self) -> "TextEmbedding":
        # Double-checked locking: load the model once even if two requests
        # arrive at the same time.
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from fastembed import TextEmbedding

                    logger.info("Loading embedding model %s", self.model_name)
                    self._model = TextEmbedding(
                        self.model_name,
                        cache_dir=self._cache_dir,
                    )

        return self._model

    def _check(self, vectors: list[list[float]]) -> list[list[float]]:
        for vector in vectors:
            if len(vector) != self.dimensions:
                raise RuntimeError(
                    f"Embedding model returned {len(vector)} dimensions, "
                    f"expected {self.dimensions}"
                )

        return vectors

    def _embed_documents_sync(self, texts: Sequence[str]) -> list[list[float]]:
        model = self._get_model()
        return self._check(
            [
                v.tolist()
                for v in model.passage_embed(list(texts), batch_size=EMBED_BATCH_SIZE)
            ]
        )

    def _embed_query_sync(self, text: str) -> list[float]:
        model = self._get_model()
        return self._check([v.tolist() for v in model.query_embed([text])])[0]

    # Embedding is CPU-heavy: run it in a worker thread so the event loop
    # keeps serving other requests.
    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []

        return await run_in_threadpool(self._embed_documents_sync, texts)

    async def embed_query(self, text: str) -> list[float]:
        return await run_in_threadpool(self._embed_query_sync, text)
