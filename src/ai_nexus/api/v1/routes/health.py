import logging

from fastapi import APIRouter, status

from ai_nexus.core.config import get_settings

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
    logger.info("Readiness check performed")

    return {"status": "ready"}


@router.get("/")
async def health_check():
    settings = get_settings()

    return {
        "status": "healthy",
        "service": settings.app_name,
        "version": settings.app_version,
    }
