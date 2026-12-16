import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import BadRequestException, NotFoundException
from ai_nexus.core.security import (
    api_key_display_prefix,
    generate_api_key,
    hash_api_key,
)
from ai_nexus.models.api_key import ApiKey
from ai_nexus.repositories.api_key_repository import ApiKeyRepository
from ai_nexus.schemas.api_key import ApiKeyCreate, ApiKeyCreated, ApiKeyResponse


class ApiKeyService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = ApiKeyRepository(session)

    async def create(self, user_id: uuid.UUID, data: ApiKeyCreate) -> ApiKeyCreated:
        settings = get_settings()

        active = await self.repository.count_active_for_user(user_id)

        if active >= settings.api_key_max_per_user:
            raise BadRequestException(
                f"You can have at most {settings.api_key_max_per_user} active API keys"
            )

        raw_key = generate_api_key()
        expires_at = (
            datetime.now(UTC) + timedelta(days=data.expires_in_days)
            if data.expires_in_days
            else None
        )

        try:
            api_key = await self.repository.create(
                user_id=user_id,
                name=data.name.strip(),
                key_hash=hash_api_key(raw_key),
                key_prefix=api_key_display_prefix(raw_key),
                expires_at=expires_at,
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

        # The plain key is returned exactly once and never stored.
        return ApiKeyCreated(
            **ApiKeyResponse.model_validate(api_key).model_dump(),
            api_key=raw_key,
        )

    async def list_for_user(self, user_id: uuid.UUID) -> list[ApiKey]:
        return await self.repository.list_for_user(user_id)

    async def revoke(self, user_id: uuid.UUID, api_key_id: uuid.UUID) -> ApiKey:
        api_key = await self.repository.get_for_user(api_key_id, user_id)

        if api_key is None:
            raise NotFoundException("API key not found")

        try:
            api_key = await self.repository.revoke(api_key)
            await self.session.commit()
            return api_key
        except Exception:
            await self.session.rollback()
            raise
