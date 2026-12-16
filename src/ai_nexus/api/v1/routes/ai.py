from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.db.database import get_db
from ai_nexus.dependencies.auth import Principal, get_current_principal
from ai_nexus.dependencies.providers import get_llm_provider
from ai_nexus.dependencies.rate_limit import rate_limit_by_user
from ai_nexus.providers.llm import ChatMessage, LLMProvider
from ai_nexus.schemas.ai import CompletionRequest, CompletionResponse
from ai_nexus.services.ai_service import AIService
from ai_nexus.services.prompts import SYSTEM_PROMPT

router = APIRouter(prefix="/ai", tags=["AI"])


@router.post(
    "/complete",
    response_model=CompletionResponse,
    dependencies=[Depends(rate_limit_by_user("ai"))],
)
async def complete(
    data: CompletionRequest,
    principal: Annotated[Principal, Depends(get_current_principal)],
    llm: Annotated[LLMProvider, Depends(get_llm_provider)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> CompletionResponse:
    """One-off completion without a stored conversation."""
    service = AIService(session, llm)

    result = await service.complete(
        [
            ChatMessage(role="system", content=data.system_prompt or SYSTEM_PROMPT),
            ChatMessage(role="user", content=data.prompt),
        ],
        user_id=principal.user.id,
        api_key_id=principal.api_key_id,
    )

    await session.commit()  # persist the usage log

    return CompletionResponse(
        content=result.content,
        model=result.model,
        input_tokens=result.input_tokens,
        output_tokens=result.output_tokens,
        latency_ms=result.latency_ms,
    )
