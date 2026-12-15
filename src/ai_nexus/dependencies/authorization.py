from typing import Annotated

from fastapi import Depends

from ai_nexus.core.exceptions import ForbiddenException
from ai_nexus.dependencies.auth import get_current_user
from ai_nexus.models.user import User


async def require_admin(
    current_user: Annotated[
        User,
        Depends(get_current_user),
    ],
) -> User:
    if current_user.role != "admin":
        raise ForbiddenException("Admin access required")

    return current_user
