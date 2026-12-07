import asyncio
import logging

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from ai_nexus.core.config import get_settings
from ai_nexus.db.database import AsyncSessionLocal

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/health",
    tags=["Health"],
)


@router.get("/live", status_code=status.HTTP_200_OK)
async def liveness():
    return {"status": "alive"}


@router.get("/ready", status_code=status.HTTP_200_OK)
async def readiness():
    try:
        async with asyncio.timeout(5):
            async with AsyncSessionLocal() as session:
                await session.execute(text("SELECT 1"))

    except (SQLAlchemyError, TimeoutError, OSError):
        logger.exception("Database readiness check failed")

        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "not_ready",
                "database": "unavailable",
            },
        )

    return {
        "status": "ready",
        "database": "connected",
    }


@router.get("/")
async def health_check():
    settings = get_settings()

    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
    }
