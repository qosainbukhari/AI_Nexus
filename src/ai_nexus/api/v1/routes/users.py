from typing import Annotated

from fastapi import APIRouter, Depends, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.db.database import get_db
from ai_nexus.dependencies.auth import get_current_user
from ai_nexus.dependencies.redis import get_redis
from ai_nexus.models.user import User
from ai_nexus.schemas.oauth import OAuthConnectionResponse
from ai_nexus.schemas.usage import UsageSummary
from ai_nexus.schemas.user import PasswordChange, UserResponse, UserUpdate
from ai_nexus.services.user_service import UserService

router = APIRouter(
    prefix="/users",
    tags=["Users"],
)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
async def get_my_profile(
    current_user: Annotated[User, Depends(get_current_user)],
) -> UserResponse:
    return UserResponse.model_validate(current_user)


@router.patch("/me", response_model=UserResponse)
async def update_my_profile(
    data: UserUpdate,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> UserResponse:
    user = await UserService(session, redis).update_profile(current_user, data)
    return UserResponse.model_validate(user)


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
async def change_my_password(
    data: PasswordChange,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> Response:
    """Change (or, for OAuth-only accounts, set) the password.
    All existing sessions are logged out."""
    await UserService(session, redis).change_password(current_user, data)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me/usage", response_model=UsageSummary)
async def get_my_usage(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> UsageSummary:
    return await UserService(session, redis).usage_summary(current_user)


@router.get("/me/oauth", response_model=list[OAuthConnectionResponse])
async def list_my_oauth_connections(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> list[OAuthConnectionResponse]:
    connections = await UserService(session, redis).list_oauth_connections(current_user)
    return [OAuthConnectionResponse.model_validate(c) for c in connections]


@router.delete("/me/oauth/{provider}", status_code=status.HTTP_204_NO_CONTENT)
async def unlink_my_oauth_connection(
    provider: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> Response:
    await UserService(session, redis).unlink_oauth(current_user, provider)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
