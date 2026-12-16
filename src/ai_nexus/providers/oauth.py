"""OAuth 2.0 provider clients (GitHub, Google) using the authorization-code
flow with PKCE.

Flow:
  1. We redirect the user to the provider with a random `state` and a PKCE
     `code_challenge`.
  2. The provider redirects back to our callback with `code` + `state`.
  3. We exchange `code` (+ the PKCE `code_verifier`) for tokens, server-to-
     server, using our client secret.
  4. We fetch the user's profile and verified email.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from urllib.parse import urlencode

import httpx

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import (
    ExternalServiceException,
    NotFoundException,
    ServiceUnavailableException,
)

logger = logging.getLogger(__name__)

HTTP_TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class OAuthTokens:
    access_token: str
    refresh_token: str | None
    scopes: str
    expires_at: datetime | None


@dataclass(frozen=True)
class OAuthUserInfo:
    provider_account_id: str
    email: str | None
    email_verified: bool
    name: str | None


class OAuthProvider(Protocol):
    name: str

    def authorization_url(
        self, state: str, code_challenge: str, redirect_uri: str
    ) -> str: ...

    async def exchange_code(
        self, code: str, code_verifier: str, redirect_uri: str
    ) -> OAuthTokens: ...

    async def fetch_user(self, tokens: OAuthTokens) -> OAuthUserInfo: ...


class _BaseProvider:
    name = ""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.client_id = client_id
        self.client_secret = client_secret
        self._transport = transport

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=HTTP_TIMEOUT_SECONDS,
            transport=self._transport,
            headers={"Accept": "application/json"},
        )

    async def _request(
        self,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> Any:
        try:
            async with self._client() as client:
                response = await client.request(method, url, **kwargs)
                response.raise_for_status()
                return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            logger.warning("%s OAuth request failed: %s", self.name, type(exc).__name__)
            raise ExternalServiceException(
                "Could not complete sign-in with the provider",
                status_code=502,
                error_code="OAUTH_PROVIDER_ERROR",
            ) from exc

    @staticmethod
    def _expires_at(payload: dict[str, Any]) -> datetime | None:
        expires_in = payload.get("expires_in")
        if isinstance(expires_in, int | float) and expires_in > 0:
            return datetime.now(UTC) + timedelta(seconds=int(expires_in))
        return None

    def _tokens(self, payload: dict[str, Any], default_scopes: str) -> OAuthTokens:
        access_token = payload.get("access_token")

        if not isinstance(access_token, str) or not access_token:
            # e.g. GitHub returns 200 with {"error": "bad_verification_code"}
            raise ExternalServiceException(
                "Sign-in with the provider failed",
                status_code=400,
                error_code="OAUTH_CODE_INVALID",
            )

        return OAuthTokens(
            access_token=access_token,
            refresh_token=payload.get("refresh_token"),
            scopes=str(payload.get("scope") or default_scopes),
            expires_at=self._expires_at(payload),
        )


class GitHubOAuthProvider(_BaseProvider):
    name = "github"
    scopes = "read:user user:email"

    def authorization_url(
        self, state: str, code_challenge: str, redirect_uri: str
    ) -> str:
        query = urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": redirect_uri,
                "scope": self.scopes,
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
                "allow_signup": "true",
            }
        )
        return f"https://github.com/login/oauth/authorize?{query}"

    async def exchange_code(
        self, code: str, code_verifier: str, redirect_uri: str
    ) -> OAuthTokens:
        payload = await self._request(
            "POST",
            "https://github.com/login/oauth/access_token",
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "code": code,
                "redirect_uri": redirect_uri,
                "code_verifier": code_verifier,
            },
        )
        return self._tokens(payload, self.scopes)

    async def fetch_user(self, tokens: OAuthTokens) -> OAuthUserInfo:
        headers = {"Authorization": f"Bearer {tokens.access_token}"}

        profile = await self._request(
            "GET", "https://api.github.com/user", headers=headers
        )
        emails = await self._request(
            "GET", "https://api.github.com/user/emails", headers=headers
        )

        primary = next(
            (
                item
                for item in emails
                if isinstance(item, dict)
                and item.get("primary")
                and item.get("verified")
            ),
            None,
        )

        return OAuthUserInfo(
            provider_account_id=str(profile["id"]),
            email=primary["email"] if primary else None,
            email_verified=primary is not None,
            name=profile.get("name") or profile.get("login"),
        )


class GoogleOAuthProvider(_BaseProvider):
    name = "google"
    scopes = "openid email profile"

    def authorization_url(
        self, state: str, code_challenge: str, redirect_uri: str
    ) -> str:
        query = urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": self.scopes,
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": "S256",
                "access_type": "online",
                "prompt": "select_account",
            }
        )
        return f"https://accounts.google.com/o/oauth2/v2/auth?{query}"

    async def exchange_code(
        self, code: str, code_verifier: str, redirect_uri: str
    ) -> OAuthTokens:
        payload = await self._request(
            "POST",
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "code": code,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": code_verifier,
            },
        )
        return self._tokens(payload, self.scopes)

    async def fetch_user(self, tokens: OAuthTokens) -> OAuthUserInfo:
        profile = await self._request(
            "GET",
            "https://openidconnect.googleapis.com/v1/userinfo",
            headers={"Authorization": f"Bearer {tokens.access_token}"},
        )

        return OAuthUserInfo(
            provider_account_id=str(profile["sub"]),
            email=profile.get("email"),
            email_verified=bool(profile.get("email_verified")),
            name=profile.get("name"),
        )


SUPPORTED_PROVIDERS = ("github", "google")


def get_oauth_provider(name: str) -> OAuthProvider:
    settings = get_settings()

    if name not in SUPPORTED_PROVIDERS:
        raise NotFoundException("Unsupported OAuth provider")

    if settings.oauth_token_encryption_key is None:
        raise ServiceUnavailableException("OAuth sign-in is not configured")

    if name == "github" and settings.github_client_id and settings.github_client_secret:
        return GitHubOAuthProvider(
            settings.github_client_id,
            settings.github_client_secret.get_secret_value(),
        )

    if name == "google" and settings.google_client_id and settings.google_client_secret:
        return GoogleOAuthProvider(
            settings.google_client_id,
            settings.google_client_secret.get_secret_value(),
        )

    raise ServiceUnavailableException(f"{name.title()} sign-in is not configured")


def configured_providers() -> list[str]:
    """Providers that are fully configured (used to show sign-in buttons)."""
    settings = get_settings()

    if settings.oauth_token_encryption_key is None:
        return []

    providers = []
    if settings.github_client_id and settings.github_client_secret:
        providers.append("github")
    if settings.google_client_id and settings.google_client_secret:
        providers.append("google")
    return providers
