from ai_nexus.repositories.cache_repository import CacheRepository
from ai_nexus.repositories.rate_limit_repository import RateLimitRepository


async def test_rate_limit_allows_up_to_limit(redis):
    repo = RateLimitRepository(redis)

    results = [
        await repo.hit("login", "1.2.3.4", limit=3, window_seconds=60) for _ in range(4)
    ]

    assert [r.allowed for r in results] == [True, True, True, False]
    assert results[-1].count == 4
    assert 0 < results[-1].retry_after <= 60
    assert await redis.ttl("ratelimit:login:1.2.3.4") > 0


async def test_rate_limit_scopes_and_identities_are_separate(redis):
    repo = RateLimitRepository(redis)

    await repo.hit("login", "a", limit=1, window_seconds=60)

    assert (await repo.hit("login", "b", limit=1, window_seconds=60)).allowed
    assert (await repo.hit("register", "a", limit=1, window_seconds=60)).allowed
    assert not (await repo.hit("login", "a", limit=1, window_seconds=60)).allowed


async def test_cache_roundtrip_and_delete(redis):
    cache = CacheRepository(redis)

    await cache.set_json("k", {"a": [1, 2]}, ttl=60)
    assert await cache.get_json("k") == {"a": [1, 2]}
    assert 0 < await redis.ttl("cache:k") <= 60

    await cache.delete("k")
    assert await cache.get_json("k") is None


async def test_cache_survives_redis_failure():
    class Broken:
        async def get(self, *a, **k):
            raise ConnectionError("down")

        async def set(self, *a, **k):
            raise ConnectionError("down")

    cache = CacheRepository(Broken())  # type: ignore[arg-type]

    assert await cache.get_json("k") is None
    await cache.set_json("k", 1, ttl=60)  # must not raise
