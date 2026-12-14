import uuid
from typing import Annotated

from fastapi import Depends
from fastapi.security import (
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.exceptions import UnauthorizedException
from ai_nexus.core.security import decode_access_token
from ai_nexus.db.database import get_db
from ai_nexus.models.user import User
from ai_nexus.repositories.user_repository import UserRepository

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    if credentials is None:
        raise UnauthorizedException("Authentication required")

    token = credentials.credentials

    payload = decode_access_token(token)

    user_id = uuid.UUID(payload["sub"])

    repository = UserRepository(session)

    user = await repository.get_by_id(user_id)

    if user is None or not user.is_active:
        raise UnauthorizedException("Invalid or inactive user")

    return user
