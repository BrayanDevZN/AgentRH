"""Redis assíncrono: as operações em que códigos, refresh tokens, rate limit e cache se apoiam."""

from __future__ import annotations

import logging
from datetime import timedelta

import redis.asyncio as aioredis

from rhhub.infra.config.settings import Redis as RedisSettings

log = logging.getLogger(__name__)

# Soma 1 e, só na primeira vez, define a expiração: nunca deixa contador sem prazo.
_INCREMENT_WITH_TTL = """
local total = redis.call('INCR', KEYS[1])
if total == 1 then
  redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
return total
"""


def connect(settings: RedisSettings) -> aioredis.Redis:
    """Host e porta sempre; a senha só entra se existir."""
    return aioredis.Redis(host=settings.host, port=settings.port,
                          password=settings.password.strip() if settings.has_password else None,
                          decode_responses=True, socket_timeout=5, socket_connect_timeout=5)


class RedisStore:
    def __init__(self, client):
        self.client = client

    async def set(self, key: str, value: str, ttl: timedelta | None = None) -> None:
        await self.client.set(key, value, px=int(ttl.total_seconds() * 1000) if ttl else None)

    async def set_if_absent(self, key: str, value: str, ttl: timedelta) -> bool:
        return bool(await self.client.set(key, value, px=int(ttl.total_seconds() * 1000), nx=True))

    async def get(self, key: str) -> str | None:
        return await self.client.get(key)

    async def exists(self, key: str) -> bool:
        return bool(await self.client.exists(key))

    async def delete(self, *keys: str) -> int:
        return int(await self.client.delete(*keys)) if keys else 0

    async def increment(self, key: str) -> int:
        return int(await self.client.incr(key))

    async def increment_with_ttl(self, key: str, ttl: timedelta) -> int:
        return int(await self.client.eval(_INCREMENT_WITH_TTL, 1, key, int(ttl.total_seconds() * 1000)))

    async def expire(self, key: str, ttl: timedelta) -> bool:
        return bool(await self.client.pexpire(key, int(ttl.total_seconds() * 1000)))

    async def ttl(self, key: str) -> timedelta | None:
        ms = await self.client.pttl(key)
        return timedelta(milliseconds=ms) if ms and ms > 0 else None

    async def delete_by_prefix(self, prefix: str) -> None:
        """SCAN (nunca KEYS): não trava o Redis."""
        batch: list[str] = []
        async for key in self.client.scan_iter(match=prefix + "*", count=200):
            batch.append(key)
            if len(batch) >= 100:
                await self.client.delete(*batch)
                batch = []
        if batch:
            await self.client.delete(*batch)

    async def ping(self) -> bool:
        return bool(await self.client.ping())

    async def close(self) -> None:
        await self.client.aclose()
