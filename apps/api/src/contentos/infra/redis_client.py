"""Async Redis client lifecycle and readiness checks."""

from typing import cast

from redis.asyncio import Redis

from contentos.infra.config import Settings


def build_redis_client(settings: Settings) -> Redis:
    """Create configured async Redis client."""
    return cast(
        Redis,
        Redis.from_url(
            settings.REDIS_URL.get_secret_value(),
            encoding="utf-8",
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=3,
        ),
    )


async def check_redis_readiness(client: Redis) -> bool:
    """Verify Redis connectivity via PING."""
    pong = await client.ping()
    return bool(pong)
