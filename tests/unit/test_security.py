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


def test_refresh_token_length_matches_request_schema():
    from ai_nexus.core.security import create_refresh_token

    assert len(create_refresh_token()) == 43


def test_refresh_token_hash_is_deterministic_and_hides_token():
    from ai_nexus.core.security import hash_refresh_token

    assert hash_refresh_token("abc") == hash_refresh_token("abc")
    assert "abc" not in hash_refresh_token("abc")
    assert len(hash_refresh_token("abc")) == 64


def test_access_token_roundtrip_and_type_check():
    import uuid

    from ai_nexus.core.exceptions import UnauthorizedException
    from ai_nexus.core.security import create_access_token, decode_access_token

    user_id = uuid.uuid4()
    payload = decode_access_token(create_access_token(user_id))

    assert payload["sub"] == str(user_id)
    assert payload["type"] == "access"

    with pytest.raises(UnauthorizedException):
        decode_access_token(create_access_token(user_id) + "tampered")


def test_api_key_generation_and_hashing():
    from ai_nexus.core.security import (
        api_key_display_prefix,
        generate_api_key,
        hash_api_key,
    )

    key = generate_api_key()

    assert key.startswith("nxk_")
    assert generate_api_key() != key
    assert len(hash_api_key(key)) == 64
    assert api_key_display_prefix(key) == key[:12]


def test_secret_encryption_roundtrip():
    from ai_nexus.core.security import decrypt_secret, encrypt_secret

    encrypted = encrypt_secret("provider-token")

    assert encrypted != "provider-token"
    assert decrypt_secret(encrypted) == "provider-token"
