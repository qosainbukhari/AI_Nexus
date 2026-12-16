import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.db.database import get_db
from ai_nexus.dependencies.auth import Principal, get_current_principal
from ai_nexus.dependencies.providers import get_optional_embedding_service
from ai_nexus.dependencies.rate_limit import rate_limit_by_user
from ai_nexus.schemas.document import (
    DocumentCreate,
    DocumentResponse,
    DocumentSearchResult,
    MessageSearchResult,
)
from ai_nexus.services.document_service import DocumentService
from ai_nexus.services.embedding_service import EmbeddingService

router = APIRouter(tags=["Documents & Search"])

PrincipalDep = Annotated[Principal, Depends(get_current_principal)]
SessionDep = Annotated[AsyncSession, Depends(get_db)]
EmbeddingsDep = Annotated[
    EmbeddingService | None, Depends(get_optional_embedding_service)
]


@router.post(
    "/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_by_user("documents"))],
)
async def upload_document(
    data: DocumentCreate,
    principal: PrincipalDep,
    session: SessionDep,
    embeddings: EmbeddingsDep,
) -> DocumentResponse:
    """Add a text document to your knowledge base (chunked and embedded)."""
    document = await DocumentService(session, embeddings).ingest(
        principal.user.id, data
    )
    return DocumentResponse.model_validate(document)


@router.get("/documents", response_model=list[DocumentResponse])
async def list_documents(
    principal: PrincipalDep,
    session: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[DocumentResponse]:
    documents = await DocumentService(session, None).list_for_user(
        principal.user.id, limit, offset
    )
    return [DocumentResponse.model_validate(d) for d in documents]


@router.get("/documents/{document_id}", response_model=DocumentResponse)
async def get_document(
    document_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> DocumentResponse:
    document = await DocumentService(session, None).get(principal.user.id, document_id)
    return DocumentResponse.model_validate(document)


@router.delete("/documents/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    principal: PrincipalDep,
    session: SessionDep,
) -> Response:
    await DocumentService(session, None).delete(principal.user.id, document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/search/documents",
    response_model=list[DocumentSearchResult],
    dependencies=[Depends(rate_limit_by_user("search"))],
)
async def search_documents(
    principal: PrincipalDep,
    session: SessionDep,
    embeddings: EmbeddingsDep,
    q: Annotated[str, Query(min_length=1, max_length=1000)],
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
    min_similarity: Annotated[float | None, Query(ge=0, le=1)] = None,
) -> list[DocumentSearchResult]:
    """Semantic search: finds passages by meaning, not exact words."""
    rows = await DocumentService(session, embeddings).search_documents(
        principal.user.id, q, limit, min_similarity
    )
    return [DocumentSearchResult(**row.__dict__) for row in rows]


@router.get(
    "/search/messages",
    response_model=list[MessageSearchResult],
    dependencies=[Depends(rate_limit_by_user("search"))],
)
async def search_messages(
    principal: PrincipalDep,
    session: SessionDep,
    embeddings: EmbeddingsDep,
    q: Annotated[str, Query(min_length=1, max_length=1000)],
    limit: Annotated[int, Query(ge=1, le=50)] = 10,
    min_similarity: Annotated[float | None, Query(ge=0, le=1)] = None,
) -> list[MessageSearchResult]:
    """Semantic search over your own chat history."""
    rows = await DocumentService(session, embeddings).search_messages(
        principal.user.id, q, limit, min_similarity
    )
    return [MessageSearchResult(**row.__dict__) for row in rows]
