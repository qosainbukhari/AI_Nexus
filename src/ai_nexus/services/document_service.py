import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import BadRequestException, NotFoundException
from ai_nexus.models.document import Document
from ai_nexus.repositories.document_repository import (
    ChunkSearchRow,
    DocumentRepository,
)
from ai_nexus.repositories.message_repository import (
    MessageRepository,
    MessageSearchRow,
)
from ai_nexus.schemas.document import DocumentCreate
from ai_nexus.services.chunking import chunk_text
from ai_nexus.services.embedding_service import EmbeddingService


class DocumentService:
    """Document ingestion (chunk -> embed -> store) and semantic search."""

    def __init__(
        self,
        session: AsyncSession,
        embeddings: EmbeddingService | None,
    ):
        self.session = session
        self.embeddings = embeddings
        self.repository = DocumentRepository(session)
        self.message_repository = MessageRepository(session)

    def _require_embeddings(self) -> EmbeddingService:
        if self.embeddings is None:
            raise BadRequestException("Embeddings are not enabled")
        return self.embeddings

    async def ingest(self, user_id: uuid.UUID, data: DocumentCreate) -> Document:
        settings = get_settings()
        embeddings = self._require_embeddings()

        if len(data.content) > settings.document_max_chars:
            raise BadRequestException(
                f"Document is too long (max {settings.document_max_chars} characters)"
            )

        chunks = chunk_text(
            data.content,
            chunk_size=settings.rag_chunk_size,
            overlap=settings.rag_chunk_overlap,
        )

        if not chunks:
            raise BadRequestException("Document has no text content")

        # Embed before opening the write, so a slow/failed embedding never
        # leaves a half-saved document behind.
        vectors = await embeddings.embed_documents(chunks)

        try:
            document = await self.repository.create_with_chunks(
                user_id=user_id,
                title=data.title.strip(),
                content_chars=len(data.content),
                embedding_model=embeddings.model_name,
                chunks=chunks,
                embeddings=vectors,
            )
            await self.session.commit()
            return document
        except Exception:
            await self.session.rollback()
            raise

    async def list_for_user(
        self, user_id: uuid.UUID, limit: int, offset: int
    ) -> list[Document]:
        return await self.repository.list_for_user(user_id, limit, offset)

    async def get(self, user_id: uuid.UUID, document_id: uuid.UUID) -> Document:
        document = await self.repository.get_for_user(document_id, user_id)

        if document is None:
            raise NotFoundException("Document not found")

        return document

    async def delete(self, user_id: uuid.UUID, document_id: uuid.UUID) -> None:
        document = await self.get(user_id, document_id)

        try:
            await self.repository.delete(document)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def search_documents(
        self,
        user_id: uuid.UUID,
        query: str,
        limit: int | None = None,
        min_similarity: float | None = None,
    ) -> list[ChunkSearchRow]:
        settings = get_settings()
        vector = await self._require_embeddings().embed_query(query)

        return await self.repository.search_chunks(
            user_id=user_id,
            query_embedding=vector,
            limit=limit or settings.rag_top_k,
            min_similarity=(
                settings.rag_min_similarity
                if min_similarity is None
                else min_similarity
            ),
        )

    async def search_messages(
        self,
        user_id: uuid.UUID,
        query: str,
        limit: int,
        min_similarity: float | None = None,
    ) -> list[MessageSearchRow]:
        settings = get_settings()
        vector = await self._require_embeddings().embed_query(query)

        return await self.message_repository.search_for_user(
            user_id=user_id,
            query_embedding=vector,
            limit=limit,
            min_similarity=(
                settings.rag_min_similarity
                if min_similarity is None
                else min_similarity
            ),
        )
