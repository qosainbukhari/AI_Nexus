import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.models.oauth_connection import OAuthConnection


class OAuthRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_provider_account(
        self,
        provider: str,
        provider_account_id: str,
    ) -> OAuthConnection | None:
        stmt = select(OAuthConnection).where(
            OAuthConnection.provider == provider,
            OAuthConnection.provider_account_id == provider_account_id,
        )

        result = await self.session.execute(stmt)

        return result.scalar_one_or_none()

    async def get_for_user(
        self,
        user_id: uuid.UUID,
        provider: str,
    ) -> OAuthConnection | None:
        stmt = select(OAuthConnection).where(
            OAuthConnection.user_id == user_id,
            OAuthConnection.provider == provider,
        )

        result = await self.session.execute(stmt)

        return result.scalar_one_or_none()

    async def list_for_user(self, user_id: uuid.UUID) -> list[OAuthConnection]:
        stmt = (
            select(OAuthConnection)
            .where(OAuthConnection.user_id == user_id)
            .order_by(OAuthConnection.provider)
        )

        result = await self.session.execute(stmt)

        return list(result.scalars().all())

    async def count_for_user(self, user_id: uuid.UUID) -> int:
        stmt = (
            select(func.count())
            .select_from(OAuthConnection)
            .where(OAuthConnection.user_id == user_id)
        )

        result = await self.session.execute(stmt)

        return int(result.scalar_one())

    async def upsert(
        self,
        user_id: uuid.UUID,
        provider: str,
        provider_account_id: str,
        encrypted_access_token: str,
        encrypted_refresh_token: str | None,
        scopes: str,
        expires_at: datetime | None,
    ) -> OAuthConnection:
        connection = await self.get_for_user(user_id, provider)

        if connection is None:
            connection = OAuthConnection(
                user_id=user_id,
                provider=provider,
                provider_account_id=provider_account_id,
            )
            self.session.add(connection)

        connection.provider_account_id = provider_account_id
        connection.access_token = encrypted_access_token
        connection.refresh_token = encrypted_refresh_token
        connection.scopes = scopes
        connection.expires_at = expires_at

        await self.session.flush()
        await self.session.refresh(connection)

        return connection

    async def delete(self, connection: OAuthConnection) -> None:
        await self.session.delete(connection)
        await self.session.flush()
