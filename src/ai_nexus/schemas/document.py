import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class DocumentCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    # Upper bound enforced in the service from settings.document_max_chars.
    content: str = Field(min_length=1)

    model_config = ConfigDict(extra="forbid")


class DocumentResponse(BaseModel):
    id: uuid.UUID
    title: str
    content_chars: int
    chunk_count: int
    embedding_model: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class DocumentSearchResult(BaseModel):
    document_id: uuid.UUID
    document_title: str
    chunk_index: int
    content: str
    similarity: float


class MessageSearchResult(BaseModel):
    message_id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    similarity: float
    created_at: datetime
