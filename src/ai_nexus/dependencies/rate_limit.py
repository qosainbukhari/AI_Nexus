import logging
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import RateLimitException
from ai_nexus.dependencies.auth import Principal, get_current_principal
from ai_nexus.dependencies.redis import get_redis
from ai_nexus.repositories.rate_limit_repository import RateLimitRepository

logger = logging.getLogger(__name__)

WINDOW_SECONDS = 60


async def _enforce(redis: Redis, scope: str, identity: str, limit: int) -> None:
    if not get_settings().rate_limit_enabled:
        return

    try:
        result = await RateLimitRepository(redis).hit(
            scope=scope,
            identity=identity,
            limit=limit,
            window_seconds=WINDOW_SECONDS,
        )
    except (RedisError, TimeoutError, OSError):
        # Fail open: a Redis outage should not lock everyone out.
        # Trade-off: limits are not enforced while Redis is down.
        logger.warning("Rate limiter unavailable; request allowed")
        return

    if not result.allowed:
        raise RateLimitException(retry_after=result.retry_after)


def _client_ip(request: Request) -> str:
    if get_settings().serverless:
        # Vercel's edge sets X-Real-IP to the caller's address (clients
        # cannot spoof it there).
        real_ip = request.headers.get("x-real-ip")
        if real_ip:
            return real_ip

    # Behind a reverse proxy run uvicorn with --proxy-headers so this is the
    # real client address, not the proxy's.
    return request.client.host if request.client else "unknown"


def rate_limit_by_ip(scope: str) -> Callable[..., Awaitable[None]]:
    """For unauthenticated endpoints (login, register, refresh)."""

    async def dependency(
        request: Request,
        redis: Annotated[Redis, Depends(get_redis)],
    ) -> None:
        await _enforce(
            redis,
            scope,
            _client_ip(request),
            get_settings().rate_limit_auth_per_minute,
        )

    return dependency


def rate_limit_by_user(scope: str) -> Callable[..., Awaitable[None]]:
    """For expensive authenticated endpoints (AI chat, embeddings)."""

    async def dependency(
        principal: Annotated[Principal, Depends(get_current_principal)],
        redis: Annotated[Redis, Depends(get_redis)],
    ) -> None:
        await _enforce(
            redis,
            scope,
            str(principal.user.id),
            get_settings().rate_limit_ai_per_minute,
        )

    return dependency
