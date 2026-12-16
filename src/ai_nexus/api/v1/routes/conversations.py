import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.db.database import get_db
from ai_nexus.dependencies.auth import Principal, get_current_principal
from ai_nexus.dependencies.providers import (
    get_llm_provider,
    get_optional_embedding_service,
)
from ai_nexus.dependencies.rate_limit import rate_limit_by_user
from ai_nexus.providers.llm import LLMProvider
from ai_nexus.schemas.conversation import (
    ChatRequest,
    ChatResponse,
    ConversationCreate,
    ConversationResponse,
    ConversationUpdate,
    MessageResponse,
)
from ai_nexus.services.conversation_service import ConversationService
from ai_nexus.services.embedding_service import EmbeddingService

router = APIRouter(prefix="/conversations", tags=["Conversations"])

PrincipalDep = Annotated[Principal, Depends(get_current_principal)]
SessionDep = Annotated[AsyncSession, Depends(get_db)]


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_conversation(
    data: ConversationCreate,
    principal: PrincipalDep,
    session: SessionDep,
) -> ConversationResponse:
    conversation = await ConversationService(session).create(principal.user.id, data)
    return ConversationResponse.model_validate(conversation)


@router.get("", response_model=list[ConversationResponse])
async def list_conversations(
    principal: PrincipalDep,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[ConversationResponse]:
    conversations = await ConversationService(session).list_for_user(
        principal.user.id, limit, offset
    )
    return [ConversationResponse.model_validate(c) for c in conversations]


@router.get("/{conversation_id}", response_model=ConversationResponse)
async def get_conversation(
    conversation_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> ConversationResponse:
    conversation = await ConversationService(session).get(
        principal.user.id, conversation_id
    )
    return ConversationResponse.model_validate(conversation)


@router.patch("/{conversation_id}", response_model=ConversationResponse)
async def rename_conversation(
    conversation_id: uuid.UUID,
    data: ConversationUpdate,
    principal: PrincipalDep,
    session: SessionDep,
) -> ConversationResponse:
    conversation = await ConversationService(session).rename(
        principal.user.id, conversation_id, data.title
    )
    return ConversationResponse.model_validate(conversation)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    conversation_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> Response:
    await ConversationService(session).delete(principal.user.id, conversation_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{conversation_id}/messages", response_model=list[MessageResponse])
async def list_messages(
    conversation_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[MessageResponse]:
    messages = await ConversationService(session).list_messages(
        principal.user.id, conversation_id, limit, offset
    )
    return [MessageResponse.model_validate(m) for m in messages]


@router.post(
    "/{conversation_id}/messages",
    response_model=ChatResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_by_user("ai"))],
)
async def send_message(
    conversation_id: uuid.UUID,
    data: ChatRequest,
    principal: PrincipalDep,
    session: SessionDep,
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
    embeddings: Annotated[
        EmbeddingService | None, Depends(get_optional_embedding_service)
    ],
) -> ChatResponse:
    """Send a message and get the AI reply. Set use_documents=true for RAG."""
    return await ConversationService(session).send_message(
        principal, conversation_id, data, llm, embeddings
    )
