"""Shared test setup.

Environment is configured *before* any ai_nexus import, because the database
engine is created at import time from settings.

- PostgreSQL: TEST_DATABASE_URL if set, otherwise an embedded throw-away
  server (pgserver, includes pgvector). Your real Neon database is never used.
- Redis: fakeredis with real Lua support (lupa). Your real Redis is never used.
- LLM / embeddings: deterministic fakes. No network, no model download.
"""

import hashlib
import math
import os
import re
import tempfile
import uuid
from collections.abc import AsyncIterator, Sequence
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _start_database() -> str:
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        return url

    import pgserver

    data_dir = Path(tempfile.mkdtemp(prefix="ai_nexus_pg_"))
    server = pgserver.get_server(data_dir, cleanup_mode="delete")
    server.psql("CREATE DATABASE ai_nexus_test;")
    pytest.__ai_nexus_pgserver__ = server  # keep a reference alive
    return server.get_uri("ai_nexus_test")


os.environ["AI_NEXUS_ENV_FILE"] = str(ROOT / "tests" / ".env.test-does-not-exist")
os.environ["DATABASE_URL"] = _start_database()
os.environ["DATABASE_SSL"] = "false"
os.environ["JWT_SECRET_KEY"] = "test-secret-" + "x" * 64
os.environ["REDIS_URL"] = "redis://localhost:6379/0"
os.environ["APP_ENV"] = "development"
os.environ["LOG_LEVEL"] = "WARNING"
# Fernet key for OAuth token encryption tests (not a real secret).
os.environ["OAUTH_TOKEN_ENCRYPTION_KEY"] = (
    "kBNh0e8Kc9yJ6QWnC8V7m1aF0p3xY2bZq4R5s6T7u8U="
)
os.environ["GITHUB_CLIENT_ID"] = "test-github-client"
os.environ["GITHUB_CLIENT_SECRET"] = "test-github-secret"

import fakeredis  # noqa: E402
import httpx  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import text  # noqa: E402

from ai_nexus.core.config import get_settings  # noqa: E402
from ai_nexus.core.exceptions import ExternalServiceException  # noqa: E402
from ai_nexus.core.security import hash_password  # noqa: E402
from ai_nexus.db.base import EMBEDDING_DIMENSIONS  # noqa: E402
from ai_nexus.db.database import AsyncSessionLocal, engine  # noqa: E402
from ai_nexus.main import app  # noqa: E402
from ai_nexus.models.user import User  # noqa: E402
from ai_nexus.providers.llm import ChatMessage, LLMResult  # noqa: E402
from alembic import command  # noqa: E402

get_settings.cache_clear()


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


class FakeLLM:
    name = "fake"
    model = "fake-model"

    def __init__(self) -> None:
        self.calls: list[list[ChatMessage]] = []
        self.error: Exception | None = None

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int,
        temperature: float,
    ) -> LLMResult:
        self.calls.append(list(messages))

        if self.error is not None:
            raise self.error

        return LLMResult(
            content=f"Echo: {messages[-1].content}",
            model=self.model,
            input_tokens=10,
            output_tokens=5,
            latency_ms=3,
        )

    async def close(self) -> None:
        pass


class FakeEmbeddings:
    """Bag-of-words hashing embedding: texts sharing words are similar.
    Good enough to test ranking and filtering without a real model."""

    model_name = "fake-embeddings"
    dimensions = EMBEDDING_DIMENSIONS

    def _embed(self, text: str) -> list[float]:
        vector = [0.0] * self.dimensions
        for word in re.findall(r"[a-z0-9]+", text.lower()):
            index = int(hashlib.md5(word.encode()).hexdigest(), 16) % self.dimensions
            vector[index] += 1.0
        norm = math.sqrt(sum(v * v for v in vector)) or 1.0
        return [v / norm for v in vector]

    async def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._embed(t) for t in texts]

    async def embed_query(self, text: str) -> list[float]:
        return self._embed(text)


def llm_error() -> ExternalServiceException:
    return ExternalServiceException(
        "The AI provider timed out. Please try again.",
        status_code=504,
        error_code="AI_PROVIDER_TIMEOUT",
    )


# ---------------------------------------------------------------------------
# Database
# ---------------------------------------------------------------------------


def _alembic_config() -> Config:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "alembic"))
    return config


@pytest.fixture(scope="session", autouse=True)
def migrated_database() -> None:
    """Run the real migrations: up, fully down, and up again."""
    config = _alembic_config()
    command.upgrade(config, "head")
    command.downgrade(config, "base")
    command.upgrade(config, "head")


TABLES = (
    "usage_logs",
    "document_chunks",
    "documents",
    "messages",
    "conversations",
    "api_keys",
    "oauth_connections",
    "users",
)


@pytest.fixture(autouse=True)
async def clean_database(migrated_database: None) -> AsyncIterator[None]:
    yield
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {', '.join(TABLES)} CASCADE"))


@pytest.fixture
async def db_session():
    async with AsyncSessionLocal() as session:
        yield session


# ---------------------------------------------------------------------------
# App + client
# ---------------------------------------------------------------------------


@pytest.fixture
def redis() -> fakeredis.FakeAsyncRedis:
    return fakeredis.FakeAsyncRedis(decode_responses=True)


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def fake_embeddings() -> FakeEmbeddings:
    return FakeEmbeddings()


@pytest.fixture
async def client(redis, fake_llm, fake_embeddings) -> AsyncIterator[httpx.AsyncClient]:
    # The real lifespan connects to real services, so tests set state directly.
    app.state.redis = redis
    app.state.llm = fake_llm
    app.state.embeddings = fake_embeddings

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test/api/v1"
    ) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PASSWORD = "CorrectHorse123!"


async def create_user(
    email: str | None = None,
    role: str = "user",
    is_active: bool = True,
    password: str | None = PASSWORD,
) -> User:
    async with AsyncSessionLocal() as session:
        user = User(
            name="Test User",
            email=email or f"user-{uuid.uuid4().hex[:8]}@example.com",
            hashed_password=await hash_password(password) if password else None,
            role=role,
            is_active=is_active,
        )
        session.add(user)
        await session.commit()
        await session.refresh(user)
        return user


async def login(
    client: httpx.AsyncClient, email: str, password: str = PASSWORD
) -> dict:
    response = await client.post(
        "/auth/login", json={"email": email, "password": password}
    )
    assert response.status_code == 200, response.text
    return response.json()


def bearer(tokens: dict) -> dict[str, str]:
    return {"Authorization": f"Bearer {tokens['access_token']}"}


@pytest.fixture
async def user_tokens(client) -> tuple[User, dict]:
    user = await create_user()
    tokens = await login(client, user.email)
    return user, tokens
