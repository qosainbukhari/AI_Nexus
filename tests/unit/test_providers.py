import json

import httpx
import pytest

from ai_nexus.core.exceptions import ExternalServiceException
from ai_nexus.providers.groq_provider import GroqProvider
from ai_nexus.providers.llm import ChatMessage
from ai_nexus.providers.oauth import GitHubOAuthProvider, GoogleOAuthProvider
from ai_nexus.repositories.cache_repository import CacheRepository
from ai_nexus.services.embedding_service import EmbeddingService

MESSAGES = [ChatMessage(role="user", content="Hi")]


def _groq(handler) -> GroqProvider:
    return GroqProvider(
        api_key="test-key",
        model="test-model",
        timeout_seconds=5,
        max_retries=0,
        http_client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )


async def test_groq_success():
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["model"] == "test-model"
        assert body["messages"] == [{"role": "user", "content": "Hi"}]
        return httpx.Response(
            200,
            json={
                "id": "x",
                "object": "chat.completion",
                "created": 0,
                "model": "test-model",
                "choices": [
                    {
                        "index": 0,
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "Hello!"},
                    }
                ],
                "usage": {
                    "prompt_tokens": 3,
                    "completion_tokens": 2,
                    "total_tokens": 5,
                },
            },
        )

    result = await _groq(handler).complete(MESSAGES, max_tokens=10, temperature=0)

    assert result.content == "Hello!"
    assert (result.input_tokens, result.output_tokens) == (3, 2)


@pytest.mark.parametrize(
    "status, code, http_status",
    [
        (429, "AI_PROVIDER_RATE_LIMITED", 503),
        (401, "AI_PROVIDER_UNAVAILABLE", 503),
        (500, "AI_PROVIDER_ERROR", 502),
        (400, "AI_PROVIDER_ERROR", 502),
    ],
)
async def test_groq_errors_are_translated(status, code, http_status):
    provider = _groq(
        lambda request: httpx.Response(
            status, json={"error": {"message": "secret detail"}}
        )
    )

    with pytest.raises(ExternalServiceException) as exc:
        await provider.complete(MESSAGES, max_tokens=10, temperature=0)

    assert exc.value.error_code == code
    assert exc.value.status_code == http_status
    assert "secret detail" not in exc.value.message


async def test_groq_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(ExternalServiceException) as exc:
        await _groq(handler).complete(MESSAGES, max_tokens=10, temperature=0)

    assert exc.value.status_code == 504


async def test_github_oauth_flow_and_verified_email():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/login/oauth/access_token":
            assert b"code_verifier=verifier" in request.content
            return httpx.Response(
                200, json={"access_token": "gho_x", "scope": "read:user"}
            )
        if request.url.path == "/user":
            return httpx.Response(200, json={"id": 42, "login": "octo", "name": None})
        if request.url.path == "/user/emails":
            return httpx.Response(
                200,
                json=[
                    {"email": "unverified@x.com", "primary": False, "verified": False},
                    {"email": "octo@x.com", "primary": True, "verified": True},
                ],
            )
        return httpx.Response(404)

    provider = GitHubOAuthProvider(
        "id", "secret", transport=httpx.MockTransport(handler)
    )

    url = provider.authorization_url("st", "ch", "http://cb")
    assert "state=st" in url and "code_challenge=ch" in url

    tokens = await provider.exchange_code("code", "verifier", "http://cb")
    info = await provider.fetch_user(tokens)

    assert info.provider_account_id == "42"
    assert info.email == "octo@x.com" and info.email_verified
    assert info.name == "octo"


async def test_oauth_bad_code_is_rejected():
    provider = GoogleOAuthProvider(
        "id",
        "secret",
        transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"error": "invalid_grant"})
        ),
    )

    with pytest.raises(ExternalServiceException) as exc:
        await provider.exchange_code("bad", "v", "http://cb")

    assert exc.value.error_code == "OAUTH_CODE_INVALID"


async def test_oauth_provider_http_error():
    provider = GoogleOAuthProvider(
        "id", "secret", transport=httpx.MockTransport(lambda r: httpx.Response(500))
    )

    with pytest.raises(ExternalServiceException) as exc:
        await provider.exchange_code("c", "v", "http://cb")

    assert exc.value.status_code == 502


async def test_embedding_query_cache(redis, fake_embeddings):
    calls = []
    original = fake_embeddings.embed_query

    async def counting(text):
        calls.append(text)
        return await original(text)

    fake_embeddings.embed_query = counting
    service = EmbeddingService(fake_embeddings, CacheRepository(redis))

    first = await service.embed_query("what is rag")
    second = await service.embed_query("what is rag")

    assert first == pytest.approx(second)
    assert calls == ["what is rag"]  # second call came from Redis
    assert not any("what is rag" in key for key in await redis.keys("*"))
