from collections.abc import AsyncIterator

from fastapi import Request
from redis.asyncio import Redis

from ai_nexus.core.config import get_settings
from ai_nexus.db.redis import create_redis_client


async def get_redis(request: Request) -> AsyncIterator[Redis]:
    if get_settings().serverless:
        # Short-lived function: one client per request.
        client = create_redis_client()
        try:
            yield client
        finally:
            await client.aclose()
    else:
        yield request.app.state.redis
