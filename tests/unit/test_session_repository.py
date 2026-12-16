import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from ai_nexus.core.security import create_refresh_token
from ai_nexus.repositories.session_repository import SessionRepository
from ai_nexus.schemas.session import RefreshSession


def _session(user_id=None, family_id=None, seconds=600) -> RefreshSession:
    return RefreshSession(
        user_id=user_id or uuid.uuid4(),
        family_id=family_id or uuid.uuid4(),
        expires_at=int((datetime.now(UTC) + timedelta(seconds=seconds)).timestamp()),
    )


@pytest.fixture
def repo(redis) -> SessionRepository:
    return SessionRepository(redis)


async def test_store_and_get(repo, redis):
    token, session = create_refresh_token(), _session()

    assert await repo.store_refresh_token(token, session) is True
    assert await repo.get_refresh_session(token) == session
    # Only the hash is used as the key, never the raw token.
    assert not any(token in key for key in await redis.keys("*"))
    # Same token cannot be stored twice (NX).
    assert await repo.store_refresh_token(token, session) is False


async def test_store_expired_session_rejected(repo):
    with pytest.raises(ValueError):
        await repo.store_refresh_token(create_refresh_token(), _session(seconds=-5))


async def test_rotation_then_reuse_detection(repo, redis):
    old, new, newer = (create_refresh_token() for _ in range(3))
    session = _session()
    await repo.store_refresh_token(old, session)

    assert await repo.rotate_refresh_token(old, new, session) == "rotated"

    consumed = await repo.get_refresh_session(old)
    assert consumed is not None and consumed.status == "consumed"
    assert (await repo.get_refresh_session(new)).status == "active"
    assert (
        await redis.ttl(
            f"refresh:{__import__('hashlib').sha256(old.encode()).hexdigest()}"
        )
        > 0
    )

    # Presenting the consumed token again = theft -> whole family revoked.
    assert await repo.rotate_refresh_token(old, newer, session) == "reused"
    # The legitimate newest token is now dead too.
    assert await repo.rotate_refresh_token(new, newer, session) == "revoked"
    assert await repo.get_refresh_session(newer) is None


async def test_rotation_of_unknown_token_is_invalid(repo):
    session = _session()
    assert (
        await repo.rotate_refresh_token(
            create_refresh_token(), create_refresh_token(), session
        )
        == "invalid"
    )


async def test_rotation_with_wrong_family_is_invalid(repo):
    token = create_refresh_token()
    await repo.store_refresh_token(token, _session())

    other_family = _session()
    assert (
        await repo.rotate_refresh_token(token, create_refresh_token(), other_family)
        == "invalid"
    )


async def test_concurrent_rotation_only_one_wins(repo):
    """The race from Stage 10.8.2: two requests with the same token at the
    same time. The Lua script makes exactly one of them succeed."""
    token, session = create_refresh_token(), _session()
    await repo.store_refresh_token(token, session)

    results = await asyncio.gather(
        *(
            repo.rotate_refresh_token(token, create_refresh_token(), session)
            for _ in range(10)
        )
    )

    assert results.count("rotated") == 1
    assert results.count("reused") + results.count("revoked") == 9


async def test_revoke_all_user_families(repo):
    user_id = uuid.uuid4()
    tokens = []
    for _ in range(3):
        token, session = create_refresh_token(), _session(user_id=user_id)
        await repo.store_refresh_token(token, session)
        tokens.append((token, session))

    assert await repo.revoke_all_user_families(user_id, ttl=600) == 3

    for token, session in tokens:
        result = await repo.rotate_refresh_token(token, create_refresh_token(), session)
        assert result == "revoked"


async def test_access_token_revocation(repo):
    user_id = uuid.uuid4()
    now = int(datetime.now(UTC).timestamp())

    assert not await repo.is_access_token_revoked("jti-1", user_id, now)

    await repo.revoke_access_token("jti-1", ttl=60)
    assert await repo.is_access_token_revoked("jti-1", user_id, now)

    await repo.revoke_user_access_tokens(user_id, ttl=60)
    assert await repo.is_access_token_revoked("jti-2", user_id, now - 10)
    assert await repo.is_access_token_revoked("jti-3", user_id, now)
    assert not await repo.is_access_token_revoked("jti-4", user_id, now + 10)
