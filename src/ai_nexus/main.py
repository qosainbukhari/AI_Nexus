import logging

from fastapi import FastAPI

from ai_nexus.api.v1.router import api_router
from ai_nexus.core.config import get_settings
from ai_nexus.core.exception_handlers import register_exception_handlers
from ai_nexus.core.logging import setup_logging

settings = get_settings()

setup_logging()

logger = logging.getLogger(__name__)

app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
    description="AI Nexus - AI-powered chatbot backend",
)

register_exception_handlers(app)

app.include_router(
    api_router,
    prefix=settings.api_v1_prefix,
)

logger.info("AI Nexus application initialized")


@app.get("/")
async def root():
    return {
        "message": f"Welcome to {settings.app_name}",
        "version": settings.app_version,
    }
