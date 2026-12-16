from fastapi import APIRouter

from ai_nexus.api.v1.routes import (
    admin,
    ai,
    api_keys,
    auth,
    conversations,
    documents,
    health,
    users,
)

api_router = APIRouter()

api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(admin.router)
api_router.include_router(api_keys.router)
api_router.include_router(ai.router)
api_router.include_router(conversations.router)
api_router.include_router(documents.router)
