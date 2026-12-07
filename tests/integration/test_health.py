from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from ai_nexus.main import app

client = TestClient(app)


def test_root_endpoint():
    response = client.get("/")

    assert response.status_code == 200
    assert "message" in response.json()
    assert "version" in response.json()


def test_liveness_endpoint():
    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "alive"}


def test_readiness_database_unavailable():
    with patch("ai_nexus.api.v1.routes.health.AsyncSessionLocal") as mock_factory:
        mock_session = AsyncMock()

        mock_factory.return_value.__aenter__.return_value = mock_session

        mock_session.execute.side_effect = TimeoutError("Database connection timed out")

        response = client.get("/api/v1/health/ready")

        assert response.status_code == 503

        assert response.json() == {
            "status": "not_ready",
            "database": "unavailable",
        }

        mock_session.execute.assert_awaited_once()
