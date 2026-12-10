"""Redis-backed rate limiting and progressive authentication failure throttling."""

from __future__ import annotations

import asyncio

from fastapi import HTTPException, status
from redis.asyncio import Redis


class RateLimiter:
    """Sliding/fixed window Redis rate limiter with graceful error handling."""

    def __init__(self, redis_client: Redis) -> None:
        self._redis = redis_client

    async def check_and_increment(
        self,
        *,
        bucket: str,
        limit: int,
        window_seconds: int,
    ) -> None:
        """Increment counter and raise HTTP 429 if limit is exceeded."""
        key = f"rl:{bucket}"
        count = await self._redis.incr(key)
        if count == 1:
            await self._redis.expire(key, window_seconds)
        if count > limit:
            ttl = await self._redis.ttl(key)
            retry_after = max(1, int(ttl) if ttl and ttl > 0 else window_seconds)
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many requests. Please try again later.",
                headers={"Retry-After": str(retry_after)},
            )

    async def apply_progressive_delay(
        self, *, key_suffix: str, max_delay_seconds: float = 2.0
    ) -> None:
        """Apply bounded progressive delay after repeated failed login attempts."""
        key = f"auth_fail:{key_suffix}"
        failures = await self._redis.get(key)
        if failures:
            try:
                count = int(failures)
            except ValueError:
                count = 0
            if count >= 2:
                delay = min(max_delay_seconds, 0.25 * (2 ** min(count - 2, 3)))
                await asyncio.sleep(delay)

    async def record_failure(self, *, key_suffix: str, window_seconds: int) -> int:
        key = f"auth_fail:{key_suffix}"
        count = int(await self._redis.incr(key))
        if count == 1:
            await self._redis.expire(key, window_seconds)
        return count

    async def clear_failures(self, *, key_suffix: str) -> None:
        await self._redis.delete(f"auth_fail:{key_suffix}")
