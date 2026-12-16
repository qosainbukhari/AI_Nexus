import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.db.database import get_db
from ai_nexus.dependencies.auth import get_current_user
from ai_nexus.models.user import User
from ai_nexus.schemas.api_key import ApiKeyCreate, ApiKeyCreated, ApiKeyResponse
from ai_nexus.services.api_key_service import ApiKeyService

# Managed with a JWT only: an API key cannot create or revoke API keys.
router = APIRouter(prefix="/api-keys", tags=["API Keys"])


@router.post("", response_model=ApiKeyCreated, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    data: ApiKeyCreate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ApiKeyCreated:
    """Create a key. The full key is returned only in this response."""
    return await ApiKeyService(session).create(current_user.id, data)


@router.get("", response_model=list[ApiKeyResponse])
async def list_api_keys(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> list[ApiKeyResponse]:
    keys = await ApiKeyService(session).list_for_user(current_user.id)
    return [ApiKeyResponse.model_validate(k) for k in keys]


@router.delete("/{api_key_id}", response_model=ApiKeyResponse)
async def revoke_api_key(
    api_key_id: uuid.UUID,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> ApiKeyResponse:
    api_key = await ApiKeyService(session).revoke(current_user.id, api_key_id)
    return ApiKeyResponse.model_validate(api_key)
