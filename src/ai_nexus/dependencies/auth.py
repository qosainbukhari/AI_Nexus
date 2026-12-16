import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import Depends
from fastapi.security import (
    APIKeyHeader,
    HTTPAuthorizationCredentials,
    HTTPBearer,
)
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.exceptions import (
    ServiceUnavailableException,
    UnauthorizedException,
)
from ai_nexus.core.security import decode_access_token, hash_api_key
from ai_nexus.db.database import get_db
from ai_nexus.dependencies.redis import get_redis
from ai_nexus.models.user import User
from ai_nexus.repositories.api_key_repository import ApiKeyRepository
from ai_nexus.repositories.session_repository import SessionRepository
from ai_nexus.repositories.user_repository import UserRepository

logger = logging.getLogger(__name__)

bearer_scheme = HTTPBearer(auto_error=False)
api_key_scheme = APIKeyHeader(name="X-API-Key", auto_error=False)

# Avoid a database write on every request: only refresh last_used_at
# when it is older than this.
API_KEY_LAST_USED_RESOLUTION = timedelta(minutes=1)


@dataclass(frozen=True)
class Principal:
    """Who is calling: a user, and how they authenticated."""

    user: User
    auth_method: Literal["jwt", "api_key"]
    api_key_id: uuid.UUID | None = None


async def get_access_token_payload(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    redis: Annotated[Redis, Depends(get_redis)],
) -> dict[str, Any]:
    if credentials is None:
        raise UnauthorizedException("Authentication required")

    payload = decode_access_token(credentials.credentials)

    try:
        revoked = await SessionRepository(redis).is_access_token_revoked(
            jti=payload["jti"],
            user_id=uuid.UUID(payload["sub"]),
            issued_at=int(payload["iat"]),
        )
    except (RedisError, TimeoutError, OSError) as exc:
        # Fail closed: if we cannot check revocation we must not trust
        # the token.
        logger.error("Access token revocation check failed")
        raise ServiceUnavailableException(
            "Authentication service temporarily unavailable"
        ) from exc

    if revoked:
        raise UnauthorizedException("Invalid or expired access token")

    return payload


async def get_current_user(
    payload: Annotated[dict[str, Any], Depends(get_access_token_payload)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> User:
    """JWT-only authentication (account management, admin, API keys)."""
    user_id = uuid.UUID(payload["sub"])

    user = await UserRepository(session).get_by_id(user_id)

    if user is None or not user.is_active:
        raise UnauthorizedException("Invalid or inactive user")

    return user


async def _authenticate_api_key(
    raw_key: str,
    session: AsyncSession,
) -> Principal:
    repository = ApiKeyRepository(session)

    api_key = await repository.get_by_hash(hash_api_key(raw_key))
    now = datetime.now(UTC)

    if (
        api_key is None
        or not api_key.is_active
        or (api_key.expires_at is not None and api_key.expires_at <= now)
    ):
        raise UnauthorizedException("Invalid or expired API key")

    user = await UserRepository(session).get_by_id(api_key.user_id)

    if user is None or not user.is_active:
        raise UnauthorizedException("Invalid or expired API key")

    if (
        api_key.last_used_at is None
        or now - api_key.last_used_at > API_KEY_LAST_USED_RESOLUTION
    ):
        await repository.touch_last_used(api_key.id, now)
        await session.commit()

    return Principal(user=user, auth_method="api_key", api_key_id=api_key.id)


async def get_current_principal(
    credentials: Annotated[
        HTTPAuthorizationCredentials | None,
        Depends(bearer_scheme),
    ],
    api_key: Annotated[str | None, Depends(api_key_scheme)],
    redis: Annotated[Redis, Depends(get_redis)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> Principal:
    """JWT *or* API key (AI, conversations, documents, search)."""
    if credentials is not None:
        payload = await get_access_token_payload(credentials, redis)
        user = await get_current_user(payload, session)
        return Principal(user=user, auth_method="jwt")

    if api_key:
        return await _authenticate_api_key(api_key, session)

    raise UnauthorizedException("Authentication required")
