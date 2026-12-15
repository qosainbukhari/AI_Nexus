import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.exceptions import (
    ForbiddenException,
    NotFoundException,
)
from ai_nexus.models.user import User
from ai_nexus.repositories.user_repository import UserRepository


class AdminService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.user_repository = UserRepository(session)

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

        return user

    except Exception:
        await self.session.rollback()
        raise
