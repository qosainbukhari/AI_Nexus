import uuid

from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.exceptions import (
    ForbiddenException,
    NotFoundException,
)
from ai_nexus.models.user import User
from ai_nexus.repositories.session_repository import SessionRepository
from ai_nexus.repositories.user_repository import UserRepository
from ai_nexus.services.auth_service import revoke_all_sessions


class AdminService:
    def __init__(self, session: AsyncSession, redis: Redis | None = None):
        self.session = session
        self.user_repository = UserRepository(session)
        self.session_repository = SessionRepository(redis) if redis else None

    async def get_users(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> list[User]:
        return await self.user_repository.get_all(
            limit=limit,
            offset=offset,
        )

    async def get_user(
        self,
        user_id: uuid.UUID,
    ) -> User:
        user = await self.user_repository.get_by_id(user_id)

        if user is None:
            raise NotFoundException("User not found")

        return user

    # Fixed: previously defined at module level (outside the class).
    async def update_user_status(
        self,
        user_id: uuid.UUID,
        is_active: bool,
        admin_id: uuid.UUID,
    ) -> User:
        try:
            user = await self.get_user(user_id)

            if user.id == admin_id and not is_active:
                raise ForbiddenException("You cannot suspend your own account")

            if user.role == "admin" and not is_active:
                raise ForbiddenException("Cannot suspend an administrator")

            user = await self.user_repository.update_status(
                user=user,
                is_active=is_active,
            )

            await self.session.commit()

        except Exception:
            await self.session.rollback()
            raise

        # A suspended user must be logged out everywhere immediately.
        if not is_active and self.session_repository is not None:
            await revoke_all_sessions(self.session_repository, user.id)

        return user
