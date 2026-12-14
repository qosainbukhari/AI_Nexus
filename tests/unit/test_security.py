import pytest

from ai_nexus.core.security import (
    hash_password,
    verify_password,
)


@pytest.mark.asyncio
async def test_hash_password():
    password = "TestPassword123!"

    hashed = await hash_password(password)

    assert hashed != password
    assert hashed.startswith("$argon2id$")


@pytest.mark.asyncio
async def test_verify_correct_password():
    password = "TestPassword123!"
    hashed = await hash_password(password)

    result = await verify_password(password, hashed)

    assert result is True


@pytest.mark.asyncio
async def test_verify_incorrect_password():
    hashed = await hash_password("TestPassword123!")

    result = await verify_password("WrongPassword", hashed)

    assert result is False


@pytest.mark.asyncio
async def test_password_hash_uses_random_salt():
    password = "TestPassword123!"

    hash1 = await hash_password(password)
    hash2 = await hash_password(password)

    assert hash1 != hash2
    assert await verify_password(password, hash1)
    assert await verify_password(password, hash2)
