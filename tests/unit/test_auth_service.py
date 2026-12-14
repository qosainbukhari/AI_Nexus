from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.exceptions import (
    ConflictException,
)
from ai_nexus.models.user import User
from ai_nexus.schemas.user import UserLogin, UserRegister
from ai_nexus.services.auth_service import AuthService


@pytest.fixture
def session():
    return AsyncMock(spec=AsyncSession)


@pytest.fixture
def service(session):
    return AuthService(session)


@pytest.fixture
def registration_data():
    return UserRegister(
        name="Ali Khan",
        email="ali@example.com",
        password="TestPassword123!",
    )


@pytest.mark.asyncio
async def test_register_success(service, session, registration_data):
    user = User(
        name="Ali Khan",
        email="ali@example.com",
        hashed_password="mocked-hash",
        role="user",
    )

    service.user_repository.get_by_email = AsyncMock(return_value=None)

    service.user_repository.create = AsyncMock(return_value=user)

    with patch(
        "ai_nexus.services.auth_service.hash_password",
        new_callable=AsyncMock,
        return_value="mocked-hash",
    ) as mock_hash:
        result = await service.register(registration_data)

    assert result is user

    mock_hash.assert_awaited_once_with(registration_data.password)

    service.user_repository.get_by_email.assert_awaited_once_with("ali@example.com")

    service.user_repository.create.assert_awaited_once_with(
        name="Ali Khan",
        email="ali@example.com",
        hashed_password="mocked-hash",
    )

    session.commit.assert_awaited_once()
    session.rollback.assert_not_awaited()


@pytest.mark.asyncio
async def test_register_duplicate_email(service, session, registration_data):
    service.user_repository.get_by_email = AsyncMock(
        return_value=User(email="ali@example.com")
    )

    service.user_repository.create = AsyncMock()

    with patch(
        "ai_nexus.services.auth_service.hash_password",
        new_callable=AsyncMock,
        return_value="mocked-hash",
    ):
        with pytest.raises(ConflictException):
            await service.register(registration_data)

    service.user_repository.create.assert_not_awaited()
    session.commit.assert_not_awaited()
    session.rollback.assert_awaited_once()


@pytest.fixture
def login_data():
    return UserLogin(
        email="ali@example.com",
        password="TestPassword123!",
    )


@pytest.fixture
def existing_user():
    return User(
        name="Ali Khan",
        email="ali@example.com",
        hashed_password="mocked-hash",
        role="user",
        is_active=True,
    )


@pytest.mark.asyncio
async def test_login_success(service, session, login_data, existing_user):
    # Arrange
    service.user_repository.get_by_email = AsyncMock(return_value=existing_user)

    with patch(
        "ai_nexus.services.auth_service.verify_password",
        new_callable=AsyncMock,
        return_value=True,
    ) as mock_verify:
        # Act
        result = await service.login(login_data)

    # Assert
    assert result is existing_user

    mock_verify.assert_awaited_once_with(
        login_data.password,
        existing_user.hashed_password,
    )

    session.commit.assert_not_awaited()
