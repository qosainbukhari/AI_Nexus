from typing import Any

from redis.asyncio import Redis

from ai_nexus.core.config import get_settings


def create_redis_client() -> Redis:
    settings = get_settings()
    url = settings.redis_url.get_secret_value()

    options: dict[str, Any] = {
        "decode_responses": True,
        "socket_timeout": settings.redis_socket_timeout,
        "socket_connect_timeout": settings.redis_socket_connect_timeout,
        "max_connections": settings.redis_max_connections,
    }

    # TLS options are only valid for rediss:// (TLS) connections.
    if url.startswith("rediss://"):
        options["ssl_cert_reqs"] = "required"
        options["ssl_check_hostname"] = True

    return Redis.from_url(url, **options)
