from dataclasses import dataclass

from redis.asyncio import Redis

from ai_nexus.db.redis_scripts import RATE_LIMIT_LUA


@dataclass(frozen=True)
class RateLimitResult:
    allowed: bool
    count: int
    limit: int
    retry_after: int


class RateLimitRepository:
    def __init__(self, redis: Redis):
        self.redis = redis
        self._script = redis.register_script(RATE_LIMIT_LUA)

    async def hit(
        self,
        scope: str,
        identity: str,
        limit: int,
        window_seconds: int,
    ) -> RateLimitResult:
        count, ttl = await self._script(
            keys=[f"ratelimit:{scope}:{identity}"],
            args=[window_seconds],
        )

        count = int(count)

        return RateLimitResult(
            allowed=count <= limit,
            count=count,
            limit=limit,
            retry_after=int(ttl),
        )
