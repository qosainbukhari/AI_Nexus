import asyncio
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from ai_nexus.core.config import get_settings
from ai_nexus.db.database import AsyncSessionLocal
from ai_nexus.dependencies.redis import get_redis

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/health",
    tags=["Health"],
)


@router.get("/live", status_code=status.HTTP_200_OK)
async def liveness():
    return {"status": "alive"}


@router.get(
    "/ready",
    status_code=status.HTTP_200_OK,
)
async def readiness(
    redis: Annotated[Redis, Depends(get_redis)],
):
    database_status = "connected"
    redis_status = "connected"

    try:
        async with asyncio.timeout(15):
            async with AsyncSessionLocal() as session:
                await session.execute(text("SELECT 1"))

    except (SQLAlchemyError, TimeoutError, OSError):
        database_status = "unavailable"
        logger.exception("Database readiness check failed")

    try:
        async with asyncio.timeout(5):
            await redis.ping()

    except (RedisError, TimeoutError, OSError):
        redis_status = "unavailable"
        logger.exception("Redis readiness check failed")

    is_ready = database_status == "connected" and redis_status == "connected"

    return JSONResponse(
        status_code=(
            status.HTTP_200_OK if is_ready else status.HTTP_503_SERVICE_UNAVAILABLE
        ),
        content={
            "status": "ready" if is_ready else "not_ready",
            "database": database_status,
            "redis": redis_status,
        },
    )


@router.get("/")
async def health_check():
    settings = get_settings()

    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
    }
