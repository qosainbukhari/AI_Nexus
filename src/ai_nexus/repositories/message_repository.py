import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.models.conversation import Conversation
from ai_nexus.models.message import Message


@dataclass(frozen=True)
class MessageSearchRow:
    message_id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    similarity: float
    created_at: datetime


class MessageRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        conversation_id: uuid.UUID,
        role: str,
        content: str,
        model: str | None = None,
        embedding: list[float] | None = None,
        created_at: datetime | None = None,
    ) -> Message:
        message = Message(
            conversation_id=conversation_id,
            role=role,
            content=content,
            model=model,
            embedding=embedding,
        )

        # Postgres now() is the same for the whole transaction, so the user
        # message and the reply would share a timestamp. An explicit time
        # keeps their order stable.
        if created_at is not None:
            message.created_at = created_at

        self.session.add(message)

        await self.session.flush()
        await self.session.refresh(message)

        return message

    async def list_for_conversation(
        self,
        conversation_id: uuid.UUID,
        limit: int,
        offset: int = 0,
    ) -> list[Message]:
        """Oldest first, for displaying a conversation."""
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.asc(), Message.id.asc())
            .limit(limit)
            .offset(offset)
        )

        result = await self.session.execute(stmt)

        return list(result.scalars().all())

    async def recent_for_conversation(
        self,
        conversation_id: uuid.UUID,
        limit: int,
    ) -> list[Message]:
        """The newest `limit` messages, returned oldest first (LLM history)."""
        stmt = (
            select(Message)
            .where(Message.conversation_id == conversation_id)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
        )

        result = await self.session.execute(stmt)

        return list(reversed(result.scalars().all()))

    async def search_for_user(
        self,
        user_id: uuid.UUID,
        query_embedding: list[float],
        limit: int,
        min_similarity: float,
    ) -> list[MessageSearchRow]:
        # cosine_distance = 1 - cosine_similarity
        distance = Message.embedding.cosine_distance(query_embedding)

        stmt = (
            select(Message, (1 - distance).label("similarity"))
            .join(Conversation, Conversation.id == Message.conversation_id)
            .where(
                Conversation.user_id == user_id,
                Message.embedding.is_not(None),
                distance <= 1 - min_similarity,
            )
            .order_by(distance)
            .limit(limit)
        )

        result = await self.session.execute(stmt)

        return [
            MessageSearchRow(
                message_id=message.id,
                conversation_id=message.conversation_id,
                role=message.role,
                content=message.content,
                similarity=float(similarity),
                created_at=message.created_at,
            )
            for message, similarity in result.all()
        ]
