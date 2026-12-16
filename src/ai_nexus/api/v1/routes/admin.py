import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.db.database import get_db
from ai_nexus.dependencies.authorization import require_admin
from ai_nexus.dependencies.redis import get_redis
from ai_nexus.models.user import User
from ai_nexus.schemas.user import (
    UserResponse,
    UserStatusUpdate,
)
from ai_nexus.services.admin_service import AdminService

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
)


@router.get(
    "/users",
    response_model=list[UserResponse],
    status_code=status.HTTP_200_OK,
)
async def get_users(
    admin: Annotated[User, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_db)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> list[UserResponse]:

    service = AdminService(session)

    users = await service.get_users(
        limit=limit,
        offset=offset,
    )

    return [UserResponse.model_validate(user) for user in users]


@router.get(
    "/users/{user_id}",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
async def get_user(
    user_id: uuid.UUID,
    admin: Annotated[User, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:

    service = AdminService(session)

    user = await service.get_user(user_id)

    return UserResponse.model_validate(user)


@router.patch(
    "/users/{user_id}/status",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
)
async def update_user_status(
    user_id: uuid.UUID,
    data: UserStatusUpdate,
    admin: Annotated[User, Depends(require_admin)],
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> UserResponse:
    service = AdminService(session, redis)

    user = await service.update_user_status(
        user_id=user_id,
        is_active=data.is_active,
        admin_id=admin.id,
    )

    return UserResponse.model_validate(user)
