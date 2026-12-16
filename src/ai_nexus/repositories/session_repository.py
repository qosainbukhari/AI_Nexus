import math
import uuid
from datetime import UTC, datetime
from typing import Literal, cast, get_args

from redis.asyncio import Redis

from ai_nexus.core.security import hash_refresh_token
from ai_nexus.db.redis_scripts import ROTATE_REFRESH_TOKEN_LUA
from ai_nexus.schemas.session import RefreshSession

RotationResult = Literal["rotated", "invalid", "revoked", "reused", "conflict"]

_ROTATION_RESULTS: frozenset[str] = frozenset(get_args(RotationResult))


class SessionRepository:
    """Redis storage for refresh sessions and access-token revocation.

    Key formats:
      refresh:{sha256(token)}          one refresh session (JSON RefreshSession)
      refresh_family:{family_id}       marker: whole family revoked
      user_families:{user_id}          set of family ids for "log out everywhere"
      access_blocklist:{jti}           marker: one access token revoked
      access_revoked_before:{user_id}  unix time: access tokens issued earlier
                                       are revoked
    """

    def __init__(self, redis: Redis):
        self.redis = redis
        self._rotate_script = redis.register_script(ROTATE_REFRESH_TOKEN_LUA)

    @staticmethod
    def _refresh_key(token: str) -> str:
        token_hash = hash_refresh_token(token)
        return f"refresh:{token_hash}"

    @staticmethod
    def _family_key(family_id: uuid.UUID) -> str:
        return f"refresh_family:{family_id}"

    @staticmethod
    def _user_families_key(user_id: uuid.UUID) -> str:
        return f"user_families:{user_id}"

    @staticmethod
    def _access_blocklist_key(jti: str) -> str:
        return f"access_blocklist:{jti}"

    @staticmethod
    def _access_revoked_before_key(user_id: uuid.UUID) -> str:
        return f"access_revoked_before:{user_id}"

    @staticmethod
    def _ttl_until(expires_at: int) -> int:
        ttl = math.ceil(expires_at - datetime.now(UTC).timestamp())

        if ttl <= 0:
            raise ValueError("Refresh session has expired")

        return ttl

    # ------------------------------------------------------------------
    # Refresh sessions
    # ------------------------------------------------------------------

    async def store_refresh_token(
        self,
        token: str,
        session: RefreshSession,
    ) -> bool:
        ttl = self._ttl_until(session.expires_at)

        async with self.redis.pipeline(transaction=True) as pipe:
            pipe.set(
                self._refresh_key(token),
                session.model_dump_json(),
                ex=ttl,
                nx=True,
            )
            pipe.sadd(
                self._user_families_key(session.user_id),
                str(session.family_id),
            )
            # Each login creates a family with the full lifetime, so the
            # newest family always lives longest: the set needs that TTL.
            pipe.expire(self._user_families_key(session.user_id), ttl)
            results = await pipe.execute()

        return bool(results[0])

    async def get_refresh_session(
        self,
        token: str,
    ) -> RefreshSession | None:
        value = await self.redis.get(self._refresh_key(token))

        if value is None:
            return None

        return RefreshSession.model_validate_json(value)

    async def rotate_refresh_token(
        self,
        old_token: str,
        new_token: str,
        new_session: RefreshSession,
    ) -> RotationResult:
        """Atomically consume old_token and store new_token.

        Uses absolute expiry: every token in a family shares the family's
        expires_at, so the same TTL applies to the new session and to the
        family revocation marker.
        """
        ttl = self._ttl_until(new_session.expires_at)

        result = await self._rotate_script(
            keys=[
                self._refresh_key(old_token),
                self._refresh_key(new_token),
                self._family_key(new_session.family_id),
            ],
            args=[
                str(new_session.family_id),
                new_session.model_dump_json(),
                ttl,
                ttl,
            ],
        )

        if result not in _ROTATION_RESULTS:
            raise RuntimeError("Unexpected refresh rotation result")

        return cast(RotationResult, result)

    async def revoke_family(self, family_id: uuid.UUID, ttl: int) -> None:
        await self.redis.set(self._family_key(family_id), "revoked", ex=ttl)

    async def revoke_all_user_families(self, user_id: uuid.UUID, ttl: int) -> int:
        """Revoke every refresh-token family of a user ("log out everywhere")."""
        key = self._user_families_key(user_id)
        # decode_responses=True: members are str.
        family_ids = cast(set[str], await self.redis.smembers(key))

        if not family_ids:
            return 0

        async with self.redis.pipeline(transaction=True) as pipe:
            for family_id in family_ids:
                pipe.set(f"refresh_family:{family_id}", "revoked", ex=ttl)
            # SREM (not DEL) so a family added by a login that happened in
            # the meantime is not silently forgotten.
            pipe.srem(key, *family_ids)
            await pipe.execute()

        return len(family_ids)

    # ------------------------------------------------------------------
    # Access-token revocation
    # ------------------------------------------------------------------

    async def revoke_access_token(self, jti: str, ttl: int) -> None:
        if ttl > 0:
            await self.redis.set(self._access_blocklist_key(jti), "1", ex=ttl)

    async def revoke_user_access_tokens(
        self,
        user_id: uuid.UUID,
        ttl: int,
    ) -> None:
        now = math.floor(datetime.now(UTC).timestamp())

        await self.redis.set(
            self._access_revoked_before_key(user_id),
            str(now),
            ex=ttl,
        )

    async def is_access_token_revoked(
        self,
        jti: str,
        user_id: uuid.UUID,
        issued_at: int,
    ) -> bool:
        blocked, revoked_before = await self.redis.mget(
            self._access_blocklist_key(jti),
            self._access_revoked_before_key(user_id),
        )

        if blocked is not None:
            return True

        # JWT `iat` has one-second precision, so a token issued in the same
        # second as the revocation is treated as revoked (fail safe).
        return revoked_before is not None and issued_at <= int(revoked_before)
