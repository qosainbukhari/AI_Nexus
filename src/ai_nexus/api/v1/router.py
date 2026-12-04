from fastapi import APIRouter

from ai_nexus.api.v1.routes import health

api_router = APIRouter()

api_router.include_router(health.router)
