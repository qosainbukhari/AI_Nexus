import json
import logging
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class CacheRepository:
    """Small JSON cache on top of Redis.

    A cache is an optimisation, never the source of truth, so every method
    swallows Redis errors: if Redis is down we simply recompute the value.
    """

    def __init__(self, redis: Redis, namespace: str = "cache"):
        self.redis = redis
        self.namespace = namespace

    def _key(self, key: str) -> str:
        return f"{self.namespace}:{key}"

    async def get_json(self, key: str) -> Any | None:
        try:
            value = await self.redis.get(self._key(key))
        except (RedisError, TimeoutError, OSError):
            logger.warning("Cache read failed")
            return None

        if value is None:
            return None

        try:
            return json.loads(value)
        except ValueError:
            return None

    async def set_json(self, key: str, value: Any, ttl: int) -> None:
        try:
            await self.redis.set(self._key(key), json.dumps(value), ex=ttl)
        except (RedisError, TimeoutError, OSError):
            logger.warning("Cache write failed")

    async def delete(self, key: str) -> None:
        try:
            await self.redis.delete(self._key(key))
        except (RedisError, TimeoutError, OSError):
            logger.warning("Cache delete failed")
