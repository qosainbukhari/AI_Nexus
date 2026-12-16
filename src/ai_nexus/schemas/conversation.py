import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)

    model_config = ConfigDict(extra="forbid")


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=255)

    model_config = ConfigDict(extra="forbid")


class ConversationResponse(BaseModel):
    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class MessageResponse(BaseModel):
    id: uuid.UUID
    conversation_id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    model: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=8000)
    # When true, relevant chunks from the user's documents are retrieved
    # and given to the model as context (RAG).
    use_documents: bool = False

    model_config = ConfigDict(extra="forbid")


class SourceChunk(BaseModel):
    document_id: uuid.UUID
    document_title: str
    chunk_index: int
    similarity: float


class ChatResponse(BaseModel):
    conversation_id: uuid.UUID
    user_message: MessageResponse
    assistant_message: MessageResponse
    sources: list[SourceChunk] = Field(default_factory=list)
