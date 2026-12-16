import ssl
from collections.abc import AsyncGenerator

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from ai_nexus.core.config import get_settings

settings = get_settings()

database_url = make_url(settings.database_url.get_secret_value())

database_url = database_url.set(drivername="postgresql+asyncpg")

database_url = database_url.difference_update_query(["sslmode", "channel_binding"])

connect_args: dict[str, object] = {}

if settings.database_ssl:
    connect_args["ssl"] = ssl.create_default_context()

if settings.serverless:
    # Each short-lived function instance opens its own connection per
    # request; a pool would outlive the event loop that created it.
    engine = create_async_engine(
        database_url,
        connect_args=connect_args,
        echo=False,
        hide_parameters=True,
        poolclass=NullPool,
    )
else:
    engine = create_async_engine(
        database_url,
        connect_args=connect_args,
        echo=False,
        hide_parameters=True,
        pool_size=5,
        max_overflow=5,
        pool_timeout=30,
        pool_recycle=1800,
        pool_pre_ping=True,
    )

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session
