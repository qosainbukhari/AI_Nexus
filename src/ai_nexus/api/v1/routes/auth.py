from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.db.database import get_db
from ai_nexus.schemas.token import TokenResponse
from ai_nexus.schemas.user import (
    UserLogin,
    UserRegister,
    UserResponse,
)
from ai_nexus.services.auth_service import AuthService

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    data: UserRegister,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> UserResponse:
    service = AuthService(session)

    user = await service.register(data)

    return UserResponse.model_validate(user)


@router.post(
    "/login",
    response_model=TokenResponse,
    status_code=status.HTTP_200_OK,
)
async def login(
    data: UserLogin,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> TokenResponse:
    service = AuthService(session)

    return await service.login(data)
