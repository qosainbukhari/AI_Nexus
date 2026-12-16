from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Response, status
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.db.database import get_db
from ai_nexus.dependencies.auth import get_access_token_payload, get_current_user
from ai_nexus.dependencies.rate_limit import rate_limit_by_ip
from ai_nexus.dependencies.redis import get_redis
from ai_nexus.models.user import User
from ai_nexus.providers.oauth import configured_providers, get_oauth_provider
from ai_nexus.schemas.oauth import OAuthAuthorizeResponse
from ai_nexus.schemas.token import (
    LogoutRequest,
    RefreshTokenRequest,
    TokenPairResponse,
)
from ai_nexus.schemas.user import (
    UserLogin,
    UserRegister,
    UserResponse,
)
from ai_nexus.services.auth_service import AuthService
from ai_nexus.services.oauth_service import OAuthService

router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit_by_ip("register"))],
)
async def register(
    data: UserRegister,
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> UserResponse:

    service = AuthService(session, redis)

    user = await service.register(data)

    return UserResponse.model_validate(user)


@router.post(
    "/login",
    response_model=TokenPairResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(rate_limit_by_ip("login"))],
)
async def login(
    data: UserLogin,
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> TokenPairResponse:

    service = AuthService(session, redis)

    return await service.login(data)


@router.post(
    "/refresh",
    response_model=TokenPairResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(rate_limit_by_ip("refresh"))],
)
async def refresh(
    data: RefreshTokenRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> TokenPairResponse:
    """Exchange a refresh token for a new token pair (rotation).

    The old refresh token stops working. Presenting it again is treated as
    token theft and logs out that whole session family.
    """
    return await AuthService(session, redis).refresh(data.refresh_token)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    data: LogoutRequest,
    payload: Annotated[dict[str, Any], Depends(get_access_token_payload)],
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> Response:
    await AuthService(session, redis).logout(data.refresh_token, payload)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/logout-all", status_code=status.HTTP_204_NO_CONTENT)
async def logout_all(
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> Response:
    """Log out of every device."""
    await AuthService(session, redis).logout_all(current_user.id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# OAuth (Stage 15)
# ---------------------------------------------------------------------------


@router.get("/oauth/providers", response_model=list[str])
async def oauth_providers() -> list[str]:
    """Which external sign-in providers are configured on this server."""
    return configured_providers()


@router.get(
    "/oauth/{provider}/authorize",
    response_model=OAuthAuthorizeResponse,
    dependencies=[Depends(rate_limit_by_ip("oauth"))],
)
async def oauth_authorize(
    provider: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> OAuthAuthorizeResponse:
    """Get the provider URL to start "Sign in with GitHub/Google"."""
    url = await OAuthService(session, redis).start(get_oauth_provider(provider))
    return OAuthAuthorizeResponse(authorization_url=url)


@router.post(
    "/oauth/{provider}/link",
    response_model=OAuthAuthorizeResponse,
)
async def oauth_link(
    provider: str,
    current_user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> OAuthAuthorizeResponse:
    """Get the provider URL to link an external account to the current user."""
    url = await OAuthService(session, redis).start(
        get_oauth_provider(provider),
        link_user_id=current_user.id,
    )
    return OAuthAuthorizeResponse(authorization_url=url)


@router.get(
    "/oauth/{provider}/callback",
    response_model=TokenPairResponse,
    dependencies=[Depends(rate_limit_by_ip("oauth"))],
)
async def oauth_callback(
    provider: str,
    code: Annotated[str, Query(min_length=1, max_length=2048)],
    state: Annotated[str, Query(min_length=1, max_length=256)],
    session: Annotated[AsyncSession, Depends(get_db)],
    redis: Annotated[Redis, Depends(get_redis)],
) -> TokenPairResponse:
    return await OAuthService(session, redis).callback(
        get_oauth_provider(provider), code=code, state=state
    )
