import logging
import uuid
from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import ExternalServiceException
from ai_nexus.providers.llm import ChatMessage, LLMProvider, LLMResult
from ai_nexus.repositories.usage_repository import UsageRepository

logger = logging.getLogger(__name__)


class AIService:
    """Calls the LLM and records every call (success or failure) in
    usage_logs for usage tracking and per-API-key accounting."""

    def __init__(self, session: AsyncSession, llm: LLMProvider):
        self.session = session
        self.llm = llm
        self.usage_repository = UsageRepository(session)

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        user_id: uuid.UUID,
        api_key_id: uuid.UUID | None,
    ) -> LLMResult:
        settings = get_settings()

        try:
            result = await self.llm.complete(
                messages,
                max_tokens=settings.llm_max_output_tokens,
                temperature=settings.llm_temperature,
            )
        except ExternalServiceException:
            await self._record_failure(user_id, api_key_id)
            raise

        await self.usage_repository.create(
            user_id=user_id,
            api_key_id=api_key_id,
            provider=self.llm.name,
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            latency_ms=result.latency_ms,
            status="success",
        )

        return result

    async def _record_failure(
        self,
        user_id: uuid.UUID,
        api_key_id: uuid.UUID | None,
    ) -> None:
        # Committed on its own so the failure is recorded even though the
        # request itself fails.
        try:
            await self.usage_repository.create(
                user_id=user_id,
                api_key_id=api_key_id,
                provider=self.llm.name,
                model=self.llm.model,
                input_tokens=None,
                output_tokens=None,
                latency_ms=0,
                status="failed",
            )
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            logger.exception("Could not record failed AI usage")
