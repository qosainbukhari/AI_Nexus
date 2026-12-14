import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.db.database import get_db
from ai_nexus.main import app
from ai_nexus.models.user import User


@pytest.fixture
def client():
    async def override_get_db():
        yield AsyncMock(spec=AsyncSession)

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def existing_user():
    return User(
        id=uuid.uuid4(),
        name="Ali Khan",
        email="ali@example.com",
        hashed_password="mocked-hash",
        role="user",
        is_active=True,
        created_at=datetime.now(UTC),
    )


def test_register_success(client, existing_user):
    with patch(
        "ai_nexus.api.v1.routes.auth.AuthService.register",
        new_callable=AsyncMock,
        return_value=existing_user,
    ) as mock_register:
        response = client.post(
            "/api/v1/auth/register",
            json={
                "name": "Ali Khan",
                "email": "ali@example.com",
                "password": "TestPassword123!",
            },
        )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] == str(existing_user.id)
    assert data["name"] == "Ali Khan"
    assert data["email"] == "ali@example.com"
    assert data["role"] == "user"

    assert "password" not in data
    assert "hashed_password" not in data

    mock_register.assert_awaited_once()
