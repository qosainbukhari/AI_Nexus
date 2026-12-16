from unittest.mock import AsyncMock, patch


async def test_root_endpoint(client):
    response = await client.get("http://test/")

    assert response.status_code == 200
    assert {"message", "version"} <= response.json().keys()


async def test_liveness_endpoint(client):
    response = await client.get("/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


async def test_readiness_all_connected(client):
    response = await client.get("/health/ready")

    assert response.status_code == 200
    assert response.json() == {
        "status": "ready",
        "database": "connected",
        "redis": "connected",
    }


async def test_readiness_database_unavailable(client):
    with patch("ai_nexus.api.v1.routes.health.AsyncSessionLocal") as factory:
        session = AsyncMock()
        factory.return_value.__aenter__.return_value = session
        session.execute.side_effect = TimeoutError("Database connection timed out")

        response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json() == {
        "status": "not_ready",
        "database": "unavailable",
        "redis": "connected",
    }


async def test_readiness_redis_unavailable(client, redis):
    redis.ping = AsyncMock(side_effect=ConnectionError("down"))

    response = await client.get("/health/ready")

    assert response.status_code == 503
    assert response.json()["redis"] == "unavailable"
