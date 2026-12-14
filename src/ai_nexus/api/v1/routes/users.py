from typing import Annotated

from fastapi import APIRouter, Depends, status

from ai_nexus.dependencies.auth import get_current_user
from ai_nexus.models.user import User
from ai_nexus.schemas.user import UserResponse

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
