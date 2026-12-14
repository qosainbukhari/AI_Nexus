import uuid
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from ai_nexus.schemas.user import (
    UserLogin,
    UserRegister,
    UserResponse,
)


def test_valid_user_registration():
    user = UserRegister(
        name="Ali Khan",
        email="ali@example.com",
        password="TestPassword123!",
    )

    assert user.name == "Ali Khan"
    assert user.email == "ali@example.com"


@pytest.mark.parametrize(
    "field, value",
    [
        ("name", "A"),
        ("email", "invalid-email"),
        ("password", "123"),
    ],
)
def test_invalid_user_registration(field, value):
    data = {
        "name": "Ali Khan",
        "email": "ali@example.com",
        "password": "TestPassword123!",
    }

    data[field] = value

    with pytest.raises(ValidationError) as exc:
        UserRegister(**data)

    assert exc.value.errors()[0]["loc"] == (field,)


def test_registration_rejects_role():
    with pytest.raises(ValidationError):
        UserRegister(
            name="Ali Khan",
            email="ali@example.com",
            password="TestPassword123!",
            role="admin",
        )


def test_valid_user_login():
    user = UserLogin(
        email="ali@example.com",
        password="TestPassword123!",
    )

    assert user.email == "ali@example.com"


def test_login_rejects_empty_password():
    with pytest.raises(ValidationError):
        UserLogin(
            email="ali@example.com",
            password="",
        )


def test_user_response_excludes_password():
    data = {
        "id": uuid.uuid4(),
        "name": "Ali Khan",
        "email": "ali@example.com",
        "role": "user",
        "is_active": True,
        "created_at": datetime.now(UTC),
        "hashed_password": "dummy-hash",
    }

    response = UserResponse.model_validate(data)
    result = response.model_dump()

    assert "hashed_password" not in result
    assert "password" not in result
    assert result["role"] == "user"
