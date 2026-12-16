import uuid
from datetime import datetime

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.models.api_key import ApiKey


class ApiKeyRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: uuid.UUID,
        name: str,
        key_hash: str,
        key_prefix: str,
        expires_at: datetime | None,
    ) -> ApiKey:
        api_key = ApiKey(
            user_id=user_id,
            name=name,
            key_hash=key_hash,
            key_prefix=key_prefix,
            expires_at=expires_at,
        )

        self.session.add(api_key)

        await self.session.flush()
        await self.session.refresh(api_key)

        return api_key

    async def get_by_hash(self, key_hash: str) -> ApiKey | None:
        stmt = select(ApiKey).where(ApiKey.key_hash == key_hash)

        result = await self.session.execute(stmt)

        return result.scalar_one_or_none()

    async def get_for_user(
        self,
        api_key_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> ApiKey | None:
        stmt = select(ApiKey).where(
            ApiKey.id == api_key_id,
            ApiKey.user_id == user_id,
        )

        result = await self.session.execute(stmt)

        return result.scalar_one_or_none()

    async def list_for_user(self, user_id: uuid.UUID) -> list[ApiKey]:
        stmt = (
            select(ApiKey)
            .where(ApiKey.user_id == user_id)
            .order_by(ApiKey.created_at.desc(), ApiKey.id.desc())
        )

        result = await self.session.execute(stmt)

        return list(result.scalars().all())

    async def count_active_for_user(self, user_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(ApiKey)
            .where(ApiKey.user_id == user_id, ApiKey.is_active.is_(True))
        )

        result = await self.session.execute(stmt)

        return int(result.scalar_one())

    async def revoke(self, api_key: ApiKey) -> ApiKey:
        api_key.is_active = False

        await self.session.flush()
        await self.session.refresh(api_key)

        return api_key

    async def touch_last_used(self, api_key_id: uuid.UUID, when: datetime) -> None:
        await self.session.execute(
            update(ApiKey).where(ApiKey.id == api_key_id).values(last_used_at=when)
        )
