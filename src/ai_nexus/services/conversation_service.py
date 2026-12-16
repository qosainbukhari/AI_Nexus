import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import NotFoundException
from ai_nexus.dependencies.auth import Principal
from ai_nexus.models.conversation import Conversation
from ai_nexus.models.message import Message
from ai_nexus.providers.llm import ChatMessage, LLMProvider
from ai_nexus.repositories.conversation_repository import ConversationRepository
from ai_nexus.repositories.message_repository import MessageRepository
from ai_nexus.schemas.conversation import (
    ChatRequest,
    ChatResponse,
    ConversationCreate,
    MessageResponse,
    SourceChunk,
)
from ai_nexus.services.ai_service import AIService
from ai_nexus.services.document_service import DocumentService
from ai_nexus.services.embedding_service import EmbeddingService
from ai_nexus.services.prompts import (
    SYSTEM_PROMPT,
    build_rag_system_prompt,
    title_from_message,
)

DEFAULT_TITLE = "New conversation"


class ConversationService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.conversations = ConversationRepository(session)
        self.messages = MessageRepository(session)

    # ------------------------------------------------------------------
    # CRUD (ownership enforced by the repository's user_id filter)
    # ------------------------------------------------------------------

    async def create(
        self, user_id: uuid.UUID, data: ConversationCreate
    ) -> Conversation:
        title = data.title.strip() if data.title else DEFAULT_TITLE

        try:
            conversation = await self.conversations.create(user_id, title)
            await self.session.commit()
            return conversation
        except Exception:
            await self.session.rollback()
            raise

    async def get(self, user_id: uuid.UUID, conversation_id: uuid.UUID) -> Conversation:
        conversation = await self.conversations.get_for_user(conversation_id, user_id)

        # 404 (not 403) for someone else's conversation: do not reveal
        # that the id exists.
        if conversation is None:
            raise NotFoundException("Conversation not found")

        return conversation

    async def list_for_user(
        self, user_id: uuid.UUID, limit: int, offset: int
    ) -> list[Conversation]:
        return await self.conversations.list_for_user(user_id, limit, offset)

    async def rename(
        self, user_id: uuid.UUID, conversation_id: uuid.UUID, title: str
    ) -> Conversation:
        conversation = await self.get(user_id, conversation_id)

        try:
            await self.conversations.update_title(conversation, title.strip())
            await self.session.commit()
            return conversation
        except Exception:
            await self.session.rollback()
            raise

    async def delete(self, user_id: uuid.UUID, conversation_id: uuid.UUID) -> None:
        conversation = await self.get(user_id, conversation_id)

        try:
            await self.conversations.delete(conversation)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def list_messages(
        self,
        user_id: uuid.UUID,
        conversation_id: uuid.UUID,
        limit: int,
        offset: int,
    ) -> list[Message]:
        await self.get(user_id, conversation_id)
        return await self.messages.list_for_conversation(conversation_id, limit, offset)

    # ------------------------------------------------------------------
    # Chat (Stage 12 + RAG from Stage 13)
    # ------------------------------------------------------------------

    async def send_message(
        self,
        principal: Principal,
        conversation_id: uuid.UUID,
        data: ChatRequest,
        llm: LLMProvider,
        embeddings: EmbeddingService | None,
    ) -> ChatResponse:
        settings = get_settings()
        user_id = principal.user.id

        conversation = await self.get(user_id, conversation_id)

        # 1. Conversation memory: the most recent messages.
        history = await self.messages.recent_for_conversation(
            conversation_id, settings.chat_history_limit
        )

        # 2. Retrieval (optional).
        sources: list[SourceChunk] = []
        system_prompt = SYSTEM_PROMPT

        if data.use_documents:
            chunks = await DocumentService(self.session, embeddings).search_documents(
                user_id, data.content
            )
            system_prompt = build_rag_system_prompt(chunks)
            sources = [
                SourceChunk(
                    document_id=chunk.document_id,
                    document_title=chunk.document_title,
                    chunk_index=chunk.chunk_index,
                    similarity=round(chunk.similarity, 4),
                )
                for chunk in chunks
            ]

        prompt = [
            ChatMessage(role="system", content=system_prompt),
            *(
                ChatMessage(role=message.role, content=message.content)  # type: ignore[arg-type]
                for message in history
            ),
            ChatMessage(role="user", content=data.content),
        ]

        # 3. Generation. Nothing is saved if the model fails, so the user
        #    can simply retry without a dangling unanswered message.
        result = await AIService(self.session, llm).complete(
            prompt,
            user_id=user_id,
            api_key_id=principal.api_key_id,
        )

        # 4. Embeddings for later semantic search over chat history.
        vectors = (
            await embeddings.try_embed_documents([data.content, result.content])
            if embeddings is not None
            else None
        )

        # 5. Persist both messages in one transaction.
        now = datetime.now(UTC)

        try:
            user_message = await self.messages.create(
                conversation_id=conversation.id,
                role="user",
                content=data.content,
                embedding=vectors[0] if vectors else None,
                created_at=now,
            )
            assistant_message = await self.messages.create(
                conversation_id=conversation.id,
                role="assistant",
                content=result.content,
                model=result.model,
                embedding=vectors[1] if vectors else None,
                created_at=now + timedelta(microseconds=1),
            )

            if conversation.title == DEFAULT_TITLE and not history:
                await self.conversations.update_title(
                    conversation, title_from_message(data.content)
                )

            await self.conversations.touch(conversation.id)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        return ChatResponse(
            conversation_id=conversation.id,
            user_message=MessageResponse.model_validate(user_message),
            assistant_message=MessageResponse.model_validate(assistant_message),
            sources=sources,
        )
