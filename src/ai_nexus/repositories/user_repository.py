import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.models.user import User


class UserRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_email(self, email: str) -> User | None:
        stmt = select(User).where(User.email == email)

        result = await self.session.execute(stmt)

        return result.scalar_one_or_none()

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return await self.session.get(User, user_id)

    async def create(
        self,
        name: str,
        email: str,
        hashed_password: str | None,
    ) -> User:
        user = User(
            name=name,
            email=email,
            hashed_password=hashed_password,
            role="user",
        )

        self.session.add(user)

        await self.session.flush()
        await self.session.refresh(user)

        return user

    # Fixed: these two methods were previously indented at module level,
    # outside the class, so admin endpoints failed with AttributeError.
    async def get_all(
        self,
        limit: int = 20,
        offset: int = 0,
    ) -> list[User]:
        stmt = (
            select(User)
            .order_by(User.created_at.desc(), User.id.desc())
            .limit(limit)
            .offset(offset)
        )

        result = await self.session.execute(stmt)

        return list(result.scalars().all())

    async def count(self) -> int:
        result = await self.session.execute(select(func.count()).select_from(User))

        return int(result.scalar_one())

    async def update_status(
        self,
        user: User,
        is_active: bool,
    ) -> User:
        user.is_active = is_active

        await self.session.flush()
        await self.session.refresh(user)

        return user

    async def update_name(self, user: User, name: str) -> User:
        user.name = name

        await self.session.flush()
        await self.session.refresh(user)

        return user

    async def update_password(self, user: User, hashed_password: str) -> User:
        user.hashed_password = hashed_password

        await self.session.flush()
        await self.session.refresh(user)

        return user
