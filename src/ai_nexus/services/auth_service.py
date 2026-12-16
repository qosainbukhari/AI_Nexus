import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import (
    ConflictException,
    ServiceUnavailableException,
    UnauthorizedException,
)
from ai_nexus.core.security import (
    DUMMY_HASH,
    create_access_token,
    create_refresh_token,
    get_remaining_token_ttl,
    hash_password,
    verify_password,
)
from ai_nexus.models.user import User
from ai_nexus.repositories.session_repository import SessionRepository
from ai_nexus.repositories.user_repository import UserRepository
from ai_nexus.schemas.session import RefreshSession
from ai_nexus.schemas.token import TokenPairResponse
from ai_nexus.schemas.user import UserLogin, UserRegister

logger = logging.getLogger(__name__)

REDIS_ERRORS = (RedisError, TimeoutError, OSError)

INVALID_REFRESH_MESSAGE = "Invalid or expired refresh token"


def _redis_unavailable(exc: Exception) -> ServiceUnavailableException:
    logger.error("Session store unavailable: %s", type(exc).__name__)
    return ServiceUnavailableException("Authentication service temporarily unavailable")


class AuthService:
    def __init__(
        self,
        session: AsyncSession,
        redis: Redis,
    ):
        self.session = session
        self.user_repository = UserRepository(session)
        self.session_repository = SessionRepository(redis)

    # ------------------------------------------------------------------
    # Registration and login
    # ------------------------------------------------------------------

    async def register(self, data: UserRegister) -> User:
        email = str(data.email).strip().lower()

        hashed_password = await hash_password(data.password)

        try:
            existing_user = await self.user_repository.get_by_email(email)

            if existing_user is not None:
                raise ConflictException("Email already registered")

            user = await self.user_repository.create(
                name=data.name,
                email=email,
                hashed_password=hashed_password,
            )

            await self.session.commit()

            return user

        except IntegrityError as exc:
            await self.session.rollback()

            if getattr(exc.orig, "sqlstate", None) == "23505":
                raise ConflictException("Email already registered") from exc

            raise

        except Exception:
            await self.session.rollback()
            raise

    async def login(self, data: UserLogin) -> TokenPairResponse:
        email = str(data.email).strip().lower()

        user = await self.user_repository.get_by_email(email)

        # Always run one Argon2 verification so response time does not
        # reveal whether the email exists (timing attack protection).
        if user is None or user.hashed_password is None:
            await verify_password(data.password, DUMMY_HASH)
            raise UnauthorizedException()

        is_valid = await verify_password(
            data.password,
            user.hashed_password,
        )

        if not is_valid:
            raise UnauthorizedException()

        if not user.is_active:
            raise UnauthorizedException()

        return await self.issue_token_pair(user)

    async def issue_token_pair(self, user: User) -> TokenPairResponse:
        """Start a new session (new refresh-token family) for a user."""
        settings = get_settings()

        access_token = create_access_token(user.id)
        refresh_token = create_refresh_token()

        expires_at = int(
            (
                datetime.now(UTC) + timedelta(days=settings.refresh_token_expire_days)
            ).timestamp()
        )

        refresh_session = RefreshSession(
            user_id=user.id,
            family_id=uuid.uuid4(),
            status="active",
            expires_at=expires_at,
        )

        try:
            stored = await self.session_repository.store_refresh_token(
                token=refresh_token,
                session=refresh_session,
            )

        except REDIS_ERRORS as exc:
            raise _redis_unavailable(exc) from exc

        if not stored:
            raise ServiceUnavailableException("Unable to create authentication session")

        return TokenPairResponse(
            access_token=access_token,
            refresh_token=refresh_token,
            token_type="bearer",
            expires_in=settings.access_token_expire_minutes * 60,
        )

    # ------------------------------------------------------------------
    # Refresh-token rotation (Stage 10.8.5)
    # ------------------------------------------------------------------

    async def refresh(self, refresh_token: str) -> TokenPairResponse:
        settings = get_settings()

        try:
            old_session = await self.session_repository.get_refresh_session(
                refresh_token
            )
        except REDIS_ERRORS as exc:
            raise _redis_unavailable(exc) from exc

        if old_session is None:
            raise UnauthorizedException(INVALID_REFRESH_MESSAGE)

        user = await self.user_repository.get_by_id(old_session.user_id)

        if user is None or not user.is_active:
            raise UnauthorizedException(INVALID_REFRESH_MESSAGE)

        # Absolute expiry: the new token inherits the family's expires_at,
        # so a session can never be extended beyond its original lifetime.
        new_refresh_token = create_refresh_token()
        new_session = RefreshSession(
            user_id=old_session.user_id,
            family_id=old_session.family_id,
            status="active",
            expires_at=old_session.expires_at,
        )

        try:
            result = await self.session_repository.rotate_refresh_token(
                old_token=refresh_token,
                new_token=new_refresh_token,
                new_session=new_session,
            )
        except ValueError as exc:
            # The family expired between the read and the rotation.
            raise UnauthorizedException(INVALID_REFRESH_MESSAGE) from exc
        except REDIS_ERRORS as exc:
            raise _redis_unavailable(exc) from exc

        if result == "reused":
            # A consumed token came back: someone has a copy of it.
            # The script has already revoked the whole family.
            logger.warning(
                "Refresh token reuse detected; session family revoked "
                "(user_id=%s, family_id=%s)",
                old_session.user_id,
                old_session.family_id,
            )
            raise UnauthorizedException(INVALID_REFRESH_MESSAGE)

        if result in ("invalid", "revoked"):
            raise UnauthorizedException(INVALID_REFRESH_MESSAGE)

        if result == "conflict":
            raise ServiceUnavailableException("Unable to refresh session")

        return TokenPairResponse(
            access_token=create_access_token(user.id),
            refresh_token=new_refresh_token,
            token_type="bearer",
            expires_in=settings.access_token_expire_minutes * 60,
        )

    # ------------------------------------------------------------------
    # Logout and revocation (Stage 10.9)
    # ------------------------------------------------------------------

    async def logout(
        self,
        refresh_token: str,
        access_payload: dict[str, Any],
    ) -> None:
        """End the current session: revoke its refresh-token family and the
        access token used for this request. Idempotent."""
        settings = get_settings()
        user_id = uuid.UUID(access_payload["sub"])

        try:
            refresh_session = await self.session_repository.get_refresh_session(
                refresh_token
            )

            # Only revoke a family that belongs to the caller.
            if refresh_session is not None and refresh_session.user_id == user_id:
                await self.session_repository.revoke_family(
                    refresh_session.family_id,
                    ttl=settings.refresh_token_expire_days * 86400,
                )

            await self.session_repository.revoke_access_token(
                jti=access_payload["jti"],
                ttl=get_remaining_token_ttl(access_payload),
            )
        except REDIS_ERRORS as exc:
            raise _redis_unavailable(exc) from exc

    async def logout_all(self, user_id: uuid.UUID) -> None:
        await revoke_all_sessions(self.session_repository, user_id)


async def revoke_all_sessions(
    session_repository: SessionRepository,
    user_id: uuid.UUID,
) -> None:
    """Revoke every refresh token and every access token of a user.

    Used by "log out everywhere", password change and admin suspension.
    """
    settings = get_settings()

    try:
        await session_repository.revoke_all_user_families(
            user_id,
            ttl=settings.refresh_token_expire_days * 86400,
        )
        await session_repository.revoke_user_access_tokens(
            user_id,
            ttl=settings.access_token_expire_minutes * 60,
        )
    except REDIS_ERRORS as exc:
        raise _redis_unavailable(exc) from exc
