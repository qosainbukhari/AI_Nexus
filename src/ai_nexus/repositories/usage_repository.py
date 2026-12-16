import uuid

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.models.usage_log import UsageLog


class UsageRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(
        self,
        user_id: uuid.UUID,
        api_key_id: uuid.UUID | None,
        provider: str,
        model: str,
        input_tokens: int | None,
        output_tokens: int | None,
        latency_ms: int,
        status: str,
    ) -> UsageLog:
        log = UsageLog(
            user_id=user_id,
            api_key_id=api_key_id,
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            latency_ms=latency_ms,
            status=status,
        )

        self.session.add(log)
        await self.session.flush()

        return log

    async def summary_for_user(self, user_id: uuid.UUID) -> dict[str, int]:
        stmt = select(
            func.count(UsageLog.id),
            func.coalesce(
                func.sum(case((UsageLog.status == "success", 1), else_=0)), 0
            ),
            func.coalesce(func.sum(UsageLog.input_tokens), 0),
            func.coalesce(func.sum(UsageLog.output_tokens), 0),
        ).where(UsageLog.user_id == user_id)

        total, successful, input_tokens, output_tokens = (
            await self.session.execute(stmt)
        ).one()

        return {
            "total_requests": int(total),
            "successful_requests": int(successful),
            "failed_requests": int(total) - int(successful),
            "input_tokens": int(input_tokens),
            "output_tokens": int(output_tokens),
        }
