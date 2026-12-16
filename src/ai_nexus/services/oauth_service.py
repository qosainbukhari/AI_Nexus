import base64
import hashlib
import json
import logging
import secrets
import uuid

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import (
    BadRequestException,
    ConflictException,
    ServiceUnavailableException,
    UnauthorizedException,
)
from ai_nexus.core.security import encrypt_secret
from ai_nexus.models.user import User
from ai_nexus.providers.oauth import OAuthProvider, OAuthTokens, OAuthUserInfo
from ai_nexus.repositories.oauth_repository import OAuthRepository
from ai_nexus.repositories.user_repository import UserRepository
from ai_nexus.schemas.token import TokenPairResponse
from ai_nexus.services.auth_service import AuthService

logger = logging.getLogger(__name__)

STATE_TTL_SECONDS = 600


def _pkce_pair() -> tuple[str, str]:
    """PKCE: the verifier stays on our server; only its SHA-256 (the
    challenge) goes to the provider. A stolen `code` is useless without the
    verifier."""
    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    return verifier, challenge


class OAuthService:
    def __init__(self, session: AsyncSession, redis: Redis):
        self.session = session
        self.redis = redis
        self.users = UserRepository(session)
        self.connections = OAuthRepository(session)
        self.auth_service = AuthService(session, redis)

    @staticmethod
    def _redirect_uri(provider: str) -> str:
        base = get_settings().oauth_redirect_base_url.rstrip("/")
        prefix = get_settings().api_v1_prefix
        return f"{base}{prefix}/auth/oauth/{provider}/callback"

    @staticmethod
    def _state_key(state: str) -> str:
        return f"oauth_state:{state}"

    async def start(
        self,
        provider: OAuthProvider,
        link_user_id: uuid.UUID | None = None,
    ) -> str:
        """Return the provider URL to send the user to."""
        state = secrets.token_urlsafe(32)
        verifier, challenge = _pkce_pair()

        try:
            await self.redis.set(
                self._state_key(state),
                json.dumps(
                    {
                        "provider": provider.name,
                        "code_verifier": verifier,
                        "link_user_id": str(link_user_id) if link_user_id else None,
                    }
                ),
                ex=STATE_TTL_SECONDS,
            )
        except (RedisError, TimeoutError, OSError) as exc:
            raise ServiceUnavailableException(
                "Sign-in temporarily unavailable"
            ) from exc

        return provider.authorization_url(
            state=state,
            code_challenge=challenge,
            redirect_uri=self._redirect_uri(provider.name),
        )

    async def callback(
        self,
        provider: OAuthProvider,
        code: str,
        state: str,
    ) -> TokenPairResponse:
        # GETDEL makes the state single-use: replaying a callback URL fails.
        try:
            raw_state = await self.redis.getdel(self._state_key(state))
        except (RedisError, TimeoutError, OSError) as exc:
            raise ServiceUnavailableException(
                "Sign-in temporarily unavailable"
            ) from exc

        if raw_state is None:
            raise BadRequestException("Invalid or expired OAuth state")

        saved = json.loads(raw_state)

        if saved.get("provider") != provider.name:
            raise BadRequestException("Invalid or expired OAuth state")

        tokens = await provider.exchange_code(
            code=code,
            code_verifier=saved["code_verifier"],
            redirect_uri=self._redirect_uri(provider.name),
        )
        info = await provider.fetch_user(tokens)

        link_user_id = saved.get("link_user_id")

        try:
            if link_user_id:
                user = await self._link(
                    uuid.UUID(link_user_id), provider.name, info, tokens
                )
            else:
                user = await self._login_or_register(provider.name, info, tokens)
            await self.session.commit()
        except IntegrityError as exc:
            await self.session.rollback()
            raise ConflictException("This account is already linked") from exc
        except Exception:
            await self.session.rollback()
            raise

        if not user.is_active:
            raise UnauthorizedException("Account is suspended")

        return await self.auth_service.issue_token_pair(user)

    async def _store_connection(
        self,
        user: User,
        provider: str,
        info: OAuthUserInfo,
        tokens: OAuthTokens,
    ) -> None:
        await self.connections.upsert(
            user_id=user.id,
            provider=provider,
            provider_account_id=info.provider_account_id,
            encrypted_access_token=encrypt_secret(tokens.access_token),
            encrypted_refresh_token=(
                encrypt_secret(tokens.refresh_token) if tokens.refresh_token else None
            ),
            scopes=tokens.scopes,
            expires_at=tokens.expires_at,
        )

    async def _link(
        self,
        user_id: uuid.UUID,
        provider: str,
        info: OAuthUserInfo,
        tokens: OAuthTokens,
    ) -> User:
        user = await self.users.get_by_id(user_id)

        if user is None:
            raise UnauthorizedException("Invalid OAuth state")

        owner = await self.connections.get_by_provider_account(
            provider, info.provider_account_id
        )
        if owner is not None and owner.user_id != user.id:
            raise ConflictException("This account is linked to another user")

        existing = await self.connections.get_for_user(user.id, provider)
        if (
            existing is not None
            and existing.provider_account_id != info.provider_account_id
        ):
            raise ConflictException(
                f"A different {provider} account is already linked; unlink it first"
            )

        await self._store_connection(user, provider, info, tokens)
        return user

    async def _login_or_register(
        self,
        provider: str,
        info: OAuthUserInfo,
        tokens: OAuthTokens,
    ) -> User:
        connection = await self.connections.get_by_provider_account(
            provider, info.provider_account_id
        )

        if connection is not None:
            user = await self.users.get_by_id(connection.user_id)
            if user is None:
                raise UnauthorizedException("Account not found")
            await self._store_connection(user, provider, info, tokens)
            return user

        # Only trust emails the provider has verified; otherwise anyone could
        # claim someone else's email and take over their account.
        if not info.email or not info.email_verified:
            raise BadRequestException(
                "Your provider account needs a verified email address"
            )

        email = info.email.strip().lower()
        user = await self.users.get_by_email(email)

        if user is None:
            name = (info.name or email.split("@")[0]).strip()[:100]
            user = await self.users.create(
                name=name if len(name) >= 2 else "AI Nexus user",
                email=email,
                hashed_password=None,
            )
        elif await self.connections.get_for_user(user.id, provider) is not None:
            raise ConflictException(
                f"A different {provider} account is already linked to this email"
            )

        await self._store_connection(user, provider, info, tokens)
        return user
