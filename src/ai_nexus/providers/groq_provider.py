import logging
import time
from collections.abc import Sequence
from typing import Any, cast

import httpx
from groq import (
    APIConnectionError,
    APIStatusError,
    APITimeoutError,
    AsyncGroq,
    AuthenticationError,
    RateLimitError,
)

from ai_nexus.core.exceptions import ExternalServiceException
from ai_nexus.providers.llm import ChatMessage, LLMResult

logger = logging.getLogger(__name__)


class GroqProvider:
    """Async Groq chat-completion client.

    Every Groq-specific error is translated into an ExternalServiceException
    with a safe, generic message; provider details only go to the logs.
    """

    name = "groq"

    def __init__(
        self,
        api_key: str,
        model: str,
        timeout_seconds: float,
        max_retries: int,
        http_client: httpx.AsyncClient | None = None,
    ):
        self.model = model
        self._client = AsyncGroq(
            api_key=api_key,
            timeout=timeout_seconds,
            max_retries=max_retries,
            http_client=http_client,
        )

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float,
    ) -> LLMResult:
        started = time.perf_counter()

        try:
            response = await self._client.chat.completions.create(
                model=self.model,
                messages=cast(
                    Any,
                    [
                        {"role": message.role, "content": message.content}
                        for message in messages
                    ],
                ),
                max_tokens=max_tokens,
                temperature=temperature,
            )

        # Order matters: subclasses before their parent classes.
        except APITimeoutError as exc:
            logger.warning("Groq request timed out")
            raise ExternalServiceException(
                "The AI provider timed out. Please try again.",
                status_code=504,
                error_code="AI_PROVIDER_TIMEOUT",
            ) from exc

        except APIConnectionError as exc:
            logger.warning("Could not connect to Groq")
            raise ExternalServiceException(
                "The AI provider is unreachable. Please try again.",
                status_code=503,
                error_code="AI_PROVIDER_UNAVAILABLE",
            ) from exc

        except RateLimitError as exc:
            logger.warning("Groq rate limit reached")
            raise ExternalServiceException(
                "The AI provider is busy. Please try again shortly.",
                status_code=503,
                error_code="AI_PROVIDER_RATE_LIMITED",
            ) from exc

        except AuthenticationError as exc:
            logger.error("Groq rejected the API key; check GROQ_API_KEY")
            raise ExternalServiceException(
                "The AI service is not available.",
                status_code=503,
                error_code="AI_PROVIDER_UNAVAILABLE",
            ) from exc

        except APIStatusError as exc:
            logger.error("Groq returned an error (status %s)", exc.status_code)
            raise ExternalServiceException(
                "The AI provider returned an error.",
                status_code=502,
                error_code="AI_PROVIDER_ERROR",
            ) from exc

        latency_ms = int((time.perf_counter() - started) * 1000)

        if not response.choices or not response.choices[0].message.content:
            raise ExternalServiceException(
                "The AI provider returned an empty response.",
                status_code=502,
                error_code="AI_PROVIDER_ERROR",
            )

        usage = response.usage

        return LLMResult(
            content=response.choices[0].message.content,
            model=response.model or self.model,
            input_tokens=usage.prompt_tokens if usage else None,
            output_tokens=usage.completion_tokens if usage else None,
            latency_ms=latency_ms,
        )

    async def close(self) -> None:
        await self._client.close()
