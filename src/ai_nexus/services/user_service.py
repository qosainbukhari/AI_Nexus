from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.exceptions import (
    BadRequestException,
    NotFoundException,
    UnauthorizedException,
)
from ai_nexus.core.security import hash_password, verify_password
from ai_nexus.models.oauth_connection import OAuthConnection
from ai_nexus.models.user import User
from ai_nexus.repositories.oauth_repository import OAuthRepository
from ai_nexus.repositories.session_repository import SessionRepository
from ai_nexus.repositories.usage_repository import UsageRepository
from ai_nexus.repositories.user_repository import UserRepository
from ai_nexus.schemas.usage import UsageSummary
from ai_nexus.schemas.user import PasswordChange, UserUpdate
from ai_nexus.services.auth_service import revoke_all_sessions


class UserService:
    """Self-service account management for the logged-in user."""

    def __init__(self, session: AsyncSession, redis: Redis):
        self.session = session
        self.user_repository = UserRepository(session)
        self.oauth_repository = OAuthRepository(session)
        self.usage_repository = UsageRepository(session)
        self.session_repository = SessionRepository(redis)

    async def update_profile(self, user: User, data: UserUpdate) -> User:
        try:
            user = await self.user_repository.update_name(user, data.name.strip())
            await self.session.commit()
            return user
        except Exception:
            await self.session.rollback()
            raise

    async def change_password(self, user: User, data: PasswordChange) -> None:
        if user.hashed_password is not None:
            if data.current_password is None or not await verify_password(
                data.current_password, user.hashed_password
            ):
                raise UnauthorizedException("Current password is incorrect")

        new_hash = await hash_password(data.new_password)

        try:
            await self.user_repository.update_password(user, new_hash)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        # Anyone holding an old session (maybe an attacker) is logged out.
        await revoke_all_sessions(self.session_repository, user.id)

    async def list_oauth_connections(self, user: User) -> list[OAuthConnection]:
        return await self.oauth_repository.list_for_user(user.id)

    async def unlink_oauth(self, user: User, provider: str) -> None:
        connection = await self.oauth_repository.get_for_user(user.id, provider)

        if connection is None:
            raise NotFoundException("OAuth connection not found")

        # Never remove the user's last way to sign in.
        if (
            user.hashed_password is None
            and await self.oauth_repository.count_for_user(user.id) <= 1
        ):
            raise BadRequestException(
                "Set a password before unlinking your only sign-in method"
            )

        try:
            await self.oauth_repository.delete(connection)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def usage_summary(self, user: User) -> UsageSummary:
        return UsageSummary(**await self.usage_repository.summary_for_user(user.id))
