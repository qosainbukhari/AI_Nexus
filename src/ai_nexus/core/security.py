import hashlib
import math
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import jwt
from jwt.exceptions import InvalidTokenError
from pwdlib import PasswordHash
from starlette.concurrency import run_in_threadpool

from ai_nexus.core.config import get_settings
from ai_nexus.core.exceptions import UnauthorizedException

if TYPE_CHECKING:
    from cryptography.fernet import Fernet

password_hash = PasswordHash.recommended()

DUMMY_HASH = password_hash.hash("dummy-password-not-for-login")


async def hash_password(password: str) -> str:
    return await run_in_threadpool(
        password_hash.hash,
        password,
    )


async def verify_password(
    plain_password: str,
    hashed_password: str,
) -> bool:
    return await run_in_threadpool(
        password_hash.verify,
        plain_password,
        hashed_password,
    )


def create_access_token(user_id: uuid.UUID) -> str:
    settings = get_settings()

    now = datetime.now(UTC)

    expires_at = now + timedelta(minutes=settings.access_token_expire_minutes)

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": expires_at,
        "jti": str(uuid.uuid4()),
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "type": "access",
    }

    return jwt.encode(
        payload,
        settings.jwt_secret_key.get_secret_value(),
        algorithm=settings.jwt_algorithm,
    )


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key.get_secret_value(),
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            audience=settings.jwt_audience,
            options={
                "require": [
                    "sub",
                    "iat",
                    "exp",
                    "jti",
                    "iss",
                    "aud",
                    "type",
                ]
            },
        )

        if payload["type"] != "access":
            raise UnauthorizedException("Invalid token type")

        uuid.UUID(payload["sub"])
        uuid.UUID(payload["jti"])

        return payload

    except (
        InvalidTokenError,
        ValueError,
        TypeError,
        OverflowError,
    ) as exc:
        raise UnauthorizedException("Invalid or expired access token") from exc


def create_refresh_token() -> str:
    return secrets.token_urlsafe(32)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def get_remaining_token_ttl(
    payload: dict[str, Any],
) -> int:
    expires_at = payload["exp"]

    current_time = datetime.now(UTC).timestamp()

    remaining_seconds = expires_at - current_time

    return max(0, math.ceil(remaining_seconds))


# ---------------------------------------------------------------------------
# API keys
# ---------------------------------------------------------------------------

API_KEY_PREFIX = "nxk_"
API_KEY_DISPLAY_PREFIX_LENGTH = 12


def generate_api_key() -> str:
    """Return a new random API key, e.g. ``nxk_3b9...``.

    32 random bytes (256 bits) make guessing impossible, which is why a fast
    SHA-256 hash is enough for storage (unlike passwords, which need Argon2).
    """
    return f"{API_KEY_PREFIX}{secrets.token_urlsafe(32)}"


def hash_api_key(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()


def api_key_display_prefix(api_key: str) -> str:
    return api_key[:API_KEY_DISPLAY_PREFIX_LENGTH]


# ---------------------------------------------------------------------------
# Encryption of third-party secrets (OAuth provider tokens)
# ---------------------------------------------------------------------------


def _get_fernet() -> "Fernet":
    from cryptography.fernet import Fernet

    key = get_settings().oauth_token_encryption_key

    if key is None:
        raise RuntimeError("OAUTH_TOKEN_ENCRYPTION_KEY is not configured")

    return Fernet(key.get_secret_value().encode("utf-8"))


def encrypt_secret(value: str) -> str:
    return _get_fernet().encrypt(value.encode("utf-8")).decode("utf-8")


def decrypt_secret(value: str) -> str:
    return _get_fernet().decrypt(value.encode("utf-8")).decode("utf-8")
