import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.models.document import Document, DocumentChunk


@dataclass(frozen=True)
class ChunkSearchRow:
    document_id: uuid.UUID
    document_title: str
    chunk_index: int
    content: str
    similarity: float


class DocumentRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_with_chunks(
        self,
        user_id: uuid.UUID,
        title: str,
        content_chars: int,
        embedding_model: str,
        chunks: list[str],
        embeddings: list[list[float]],
    ) -> Document:
        if len(chunks) != len(embeddings):
            raise ValueError("Each chunk needs exactly one embedding")

        document = Document(
            user_id=user_id,
            title=title,
            content_chars=content_chars,
            chunk_count=len(chunks),
            embedding_model=embedding_model,
        )

        self.session.add(document)
        await self.session.flush()

        self.session.add_all(
            DocumentChunk(
                document_id=document.id,
                user_id=user_id,
                chunk_index=index,
                content=content,
                embedding=embedding,
            )
            for index, (content, embedding) in enumerate(zip(chunks, embeddings))
        )

        await self.session.flush()
        await self.session.refresh(document)

        return document

    async def get_for_user(
        self,
        document_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> Document | None:
        stmt = select(Document).where(
            Document.id == document_id,
            Document.user_id == user_id,
        )

        result = await self.session.execute(stmt)

        return result.scalar_one_or_none()

    async def list_for_user(
        self,
        user_id: uuid.UUID,
        limit: int,
        offset: int,
    ) -> list[Document]:
        stmt = (
            select(Document)
            .where(Document.user_id == user_id)
            .order_by(Document.created_at.desc(), Document.id.desc())
            .limit(limit)
            .offset(offset)
        )

        result = await self.session.execute(stmt)

        return list(result.scalars().all())

    async def delete(self, document: Document) -> None:
        await self.session.delete(document)
        await self.session.flush()

    async def search_chunks(
        self,
        user_id: uuid.UUID,
        query_embedding: list[float],
        limit: int,
        min_similarity: float,
    ) -> list[ChunkSearchRow]:
        distance = DocumentChunk.embedding.cosine_distance(query_embedding)

        stmt = (
            select(
                DocumentChunk.document_id,
                Document.title,
                DocumentChunk.chunk_index,
                DocumentChunk.content,
                (1 - distance).label("similarity"),
            )
            .join(Document, Document.id == DocumentChunk.document_id)
            .where(
                DocumentChunk.user_id == user_id,
                distance <= 1 - min_similarity,
            )
            .order_by(distance)
            .limit(limit)
        )

        result = await self.session.execute(stmt)

        return [
            ChunkSearchRow(
                document_id=row.document_id,
                document_title=row.title,
                chunk_index=row.chunk_index,
                content=row.content,
                similarity=float(row.similarity),
            )
            for row in result.all()
        ]
