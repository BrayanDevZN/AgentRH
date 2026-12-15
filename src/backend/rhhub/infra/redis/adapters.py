"""Códigos de verificação, refresh tokens e rate limit sobre o RedisStore."""

from __future__ import annotations

import hmac
import uuid
from datetime import timedelta

from rhhub.domain import exceptions as ex
from rhhub.domain.auth import CodePurpose, TokenType, six_digits
from rhhub.infra.redis.store import RedisStore

MAX_ATTEMPTS = 5
RESEND_COOLDOWN = timedelta(minutes=1)
RATE_WINDOW = timedelta(seconds=60)


class VerificationCodeStore:
    def __init__(self, redis: RedisStore):
        self.redis = redis

    async def issue(self, purpose: CodePurpose, email: str) -> str:
        key = purpose.key(email)
        code = six_digits()
        if not await self.redis.set_if_absent(key + ":cooldown", "1", RESEND_COOLDOWN):
            raise ex.TooManyRequests("Aguarde um minuto para pedir outro código.")
        await self.redis.delete(key + ":attempts")
        await self.redis.set(key, code, purpose.valid_for)
        return code

    async def verify(self, purpose: CodePurpose, email: str, code: str | None) -> None:
        key = purpose.key(email)
        expected = await self.redis.get(key)
        if expected is None:
            raise ex.Unauthorized("Código inválido ou expirado.")
        if code is not None and hmac.compare_digest(expected.encode(), code.strip().encode()):
            await self.redis.delete(key, key + ":attempts")
            return
        total = await self.redis.increment_with_ttl(key + ":attempts", purpose.valid_for)
        if total >= MAX_ATTEMPTS:
            await self.redis.delete(key, key + ":attempts")
            raise ex.TooManyRequests("Muitas tentativas. Peça um novo código.")
        raise ex.Unauthorized("Código inválido ou expirado.")


class RefreshTokenStore:
    def __init__(self, redis: RedisStore):
        self.redis = redis

    @staticmethod
    def _key(public_id: uuid.UUID) -> str:
        return f"refresh:{public_id}"

    async def save(self, public_id: uuid.UUID, token_id: str) -> None:
        await self.redis.set(self._key(public_id), token_id, TokenType.REFRESH.lifetime)

    async def is_current(self, public_id: uuid.UUID, token_id: str) -> bool:
        return (await self.redis.get(self._key(public_id))) == token_id

    async def revoke(self, public_id: uuid.UUID) -> None:
        await self.redis.delete(self._key(public_id))


class RateLimiter:
    def __init__(self, redis: RedisStore):
        self.redis = redis

    async def check(self, key: str, limit_per_minute: int) -> None:
        total = await self.redis.increment_with_ttl("rate_limit:" + key, RATE_WINDOW)
        if total > limit_per_minute:
            raise ex.TooManyRequests("Muitas requisições. Tente de novo em instantes.")
