"""Operações do Redis que o sistema usa: chaves, códigos de verificação, refresh tokens, rate limit e cache.

    cache = CacheManager.from_settings(settings)
    await cache.test()
    code = await cache.issue_code(CodePurpose.SIGNUP, "a@b.com")

As operações de chave, código, refresh token e rate limit levantam erro quando o Redis falha (ServiceUnavailable).
O cache (`cache_*`) é só um atalho e nunca levanta: qualquer falha vira "não achei", e depois de uma falha ele fica
desligado por 30 s. O TTL curto limita o estrago se uma invalidação falhar.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import time
import uuid
from datetime import timedelta
from typing import Any

import exceptions as ex
from auth import CodePurpose, TokenType, six_digits
from logs import log as _log

from .connect import RedisConnection

log = _log.getChild("cache.manage")

# Soma 1 e, só na primeira vez, define a expiração: nunca deixa contador sem prazo.
_INCREMENT_WITH_TTL = """
local total = redis.call('INCR', KEYS[1])
if total == 1 then
  redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
return total
"""

MAX_ATTEMPTS = 5
RESEND_COOLDOWN = timedelta(minutes=1)
RATE_WINDOW = timedelta(seconds=60)
CACHE_TIMEOUT = 0.3
CACHE_PAUSE = 30.0
SCAN_BATCH = 100
EMPTY_LIST = ""  # marcador de lista vazia (um item em JSON nunca é texto vazio)


def _ms(ttl: timedelta) -> int:
    return int(ttl.total_seconds() * 1000)


class CacheManager(RedisConnection):
    def __init__(self, host: str = "localhost", port: int = 6379, password: str | None = None, timeout: float = 5.0):
        super().__init__(host, port, password, timeout)
        self._cache_paused_until = 0.0

    async def _run(self, what: str, call):
        """Executa uma chamada ao Redis; falha vira ServiceUnavailable (com log)."""
        try:
            return await call
        except ex.AppException:
            raise
        except Exception as e:  # noqa: BLE001 - rede, timeout, Redis fora do ar
            log.error("Falha no Redis ao %s: %r", what, e)
            raise ex.ServiceUnavailable("Redis indisponível") from e

    # ---------------------------------------------------------------- chaves
    async def set(self, key: str, value: str, ttl: timedelta | None = None) -> None:
        await self._run(f"gravar {key}", self.client.set(key, value, px=_ms(ttl) if ttl else None))

    async def set_if_absent(self, key: str, value: str, ttl: timedelta) -> bool:
        return bool(await self._run(f"gravar {key} se ausente", self.client.set(key, value, px=_ms(ttl), nx=True)))

    async def get(self, key: str) -> str | None:
        return await self._run(f"ler {key}", self.client.get(key))

    async def exists(self, key: str) -> bool:
        return bool(await self._run(f"checar {key}", self.client.exists(key)))

    async def delete(self, *keys: str) -> int:
        if not keys:
            return 0
        return int(await self._run("apagar chaves", self.client.delete(*keys)))

    async def increment(self, key: str) -> int:
        return int(await self._run(f"incrementar {key}", self.client.incr(key)))

    async def increment_with_ttl(self, key: str, ttl: timedelta) -> int:
        return int(await self._run(f"incrementar {key} com prazo",
                                   self.client.eval(_INCREMENT_WITH_TTL, 1, key, _ms(ttl))))

    async def expire(self, key: str, ttl: timedelta) -> bool:
        return bool(await self._run(f"definir prazo de {key}", self.client.pexpire(key, _ms(ttl))))

    async def ttl(self, key: str) -> timedelta | None:
        ms = await self._run(f"ler o prazo de {key}", self.client.pttl(key))
        return timedelta(milliseconds=ms) if ms and ms > 0 else None

    async def delete_by_prefix(self, prefix: str) -> int:
        """SCAN (nunca KEYS): não trava o Redis. Devolve quantas chaves apagou."""
        removed, batch = 0, []

        async def scan():
            nonlocal removed, batch
            async for key in self.client.scan_iter(match=prefix + "*", count=200):
                batch.append(key)
                if len(batch) >= SCAN_BATCH:
                    removed += int(await self.client.delete(*batch))
                    batch = []
            if batch:
                removed += int(await self.client.delete(*batch))

        await self._run(f"apagar o prefixo {prefix}", scan())
        log.debug("Prefixo %s: %d chave(s) apagada(s)", prefix, removed)
        return removed

    # ---------------------------------------------------------------- códigos de verificação
    async def issue_code(self, purpose: CodePurpose, email: str) -> str:
        """Gera um código de 6 dígitos e o guarda pelo prazo do propósito. Um por minuto, por e-mail."""
        key = purpose.key(email)
        if not await self.set_if_absent(key + ":cooldown", "1", RESEND_COOLDOWN):
            log.warning("Novo código pedido cedo demais (%s, %s)", purpose.name, email)
            raise ex.TooManyRequests("Aguarde um minuto para pedir outro código.")
        code = six_digits()
        await self.delete(key + ":attempts")
        await self.set(key, code, purpose.valid_for)
        log.info("Código emitido (%s) para %s", purpose.name, email)
        return code

    async def verify_code(self, purpose: CodePurpose, email: str, code: str | None) -> None:
        """Confere o código e o consome. Cinco erros seguidos apagam o código."""
        key = purpose.key(email)
        expected = await self.get(key)
        if expected is None:
            log.warning("Código inexistente ou expirado (%s, %s)", purpose.name, email)
            raise ex.Unauthorized("Código inválido ou expirado.")
        if code is not None and hmac.compare_digest(expected.encode(), code.strip().encode()):
            await self.delete(key, key + ":attempts")
            log.info("Código confirmado (%s) para %s", purpose.name, email)
            return
        total = await self.increment_with_ttl(key + ":attempts", purpose.valid_for)
        if total >= MAX_ATTEMPTS:
            await self.delete(key, key + ":attempts")
            log.warning("Código bloqueado por tentativas (%s, %s)", purpose.name, email)
            raise ex.TooManyRequests("Muitas tentativas. Peça um novo código.")
        log.warning("Código incorreto (%s, %s): tentativa %d de %d", purpose.name, email, total, MAX_ATTEMPTS)
        raise ex.Unauthorized("Código inválido ou expirado.")

    # ---------------------------------------------------------------- refresh tokens
    @staticmethod
    def _refresh_key(public_id: uuid.UUID) -> str:
        return f"refresh:{public_id}"

    async def save_refresh_token(self, public_id: uuid.UUID, token_id: str) -> None:
        await self.set(self._refresh_key(public_id), token_id, TokenType.REFRESH.lifetime)
        log.debug("Refresh token guardado para %s", public_id)

    async def is_current_refresh_token(self, public_id: uuid.UUID, token_id: str) -> bool:
        return (await self.get(self._refresh_key(public_id))) == token_id

    async def revoke_refresh_token(self, public_id: uuid.UUID) -> None:
        await self.delete(self._refresh_key(public_id))
        log.info("Refresh token revogado para %s", public_id)

    # ---------------------------------------------------------------- rate limit
    async def check_rate_limit(self, key: str, limit_per_minute: int) -> None:
        total = await self.increment_with_ttl("rate_limit:" + key, RATE_WINDOW)
        if total > limit_per_minute:
            log.warning("Rate limit estourado: %s (%d de %d por minuto)", key, total, limit_per_minute)
            raise ex.TooManyRequests("Muitas requisições. Tente de novo em instantes.")

    # ---------------------------------------------------------------- cache (nunca levanta)
    def _cache_paused(self) -> bool:
        return time.monotonic() < self._cache_paused_until

    def _cache_trip(self, what: str, error: BaseException) -> None:
        if not self._cache_paused():
            log.warning("Cache indisponível (%s): %r. Seguindo sem cache por %d s", what, error, CACHE_PAUSE)
        self._cache_paused_until = time.monotonic() + CACHE_PAUSE

    async def cache_get(self, key: str) -> Any | None:
        """Valor (JSON) guardado em `key`, ou None se não há, se o cache está pausado ou se o Redis falhou."""
        if self._cache_paused():
            return None
        try:
            text = await asyncio.wait_for(self.client.get(key), CACHE_TIMEOUT)
        except Exception as e:  # noqa: BLE001
            self._cache_trip(f"ler {key}", e)
            return None
        if text is None:
            return None
        try:
            return json.loads(text)
        except ValueError:
            log.warning("Cache %s: valor ilegível, apagado", key)
            await self.cache_evict(key)
            return None

    async def cache_set(self, key: str, value: Any, ttl: timedelta) -> None:
        """Guarda `value` como JSON pelo prazo `ttl`. Valores que não viram JSON são ignorados com aviso."""
        if self._cache_paused():
            return
        try:
            text = json.dumps(value)
        except (TypeError, ValueError) as e:
            log.warning("Cache %s: valor não serializável, ignorado (%r)", key, e)
            return
        try:
            await asyncio.wait_for(self.client.set(key, text, px=_ms(ttl)), CACHE_TIMEOUT)
        except Exception as e:  # noqa: BLE001
            self._cache_trip(f"gravar {key}", e)

    async def cache_list_get(self, key: str) -> list | None:
        """Os itens guardados por cache_list_set (pode ser uma lista vazia), ou None se não há."""
        if self._cache_paused():
            return None
        try:
            items = await asyncio.wait_for(self.client.lrange(key, 0, -1), CACHE_TIMEOUT)
        except Exception as e:  # noqa: BLE001
            self._cache_trip(f"ler a lista {key}", e)
            return None
        if not items:
            return None
        try:
            return [json.loads(item) for item in items if item != EMPTY_LIST]
        except ValueError:
            log.warning("Cache %s: lista ilegível, apagada", key)
            await self.cache_evict(key)
            return None

    async def cache_list_set(self, key: str, items: list, ttl: timedelta) -> None:
        """Grava a lista inteira de uma vez, numa transação (nunca fica pela metade nem sem prazo). O Redis não guarda
        lista vazia, então ela vira um marcador."""
        if self._cache_paused():
            return
        try:
            values = [json.dumps(item) for item in items] or [EMPTY_LIST]
        except (TypeError, ValueError) as e:
            log.warning("Cache %s: valor não serializável, ignorado (%r)", key, e)
            return
        try:
            async with self.client.pipeline(transaction=True) as pipe:
                pipe.delete(key)
                pipe.rpush(key, *values)
                pipe.pexpire(key, _ms(ttl))
                await asyncio.wait_for(pipe.execute(), CACHE_TIMEOUT)
        except Exception as e:  # noqa: BLE001
            self._cache_trip(f"gravar a lista {key}", e)

    async def cache_evict(self, *keys: str) -> None:
        """A invalidação não respeita a pausa: apagar é o que evita dado velho, então sempre tenta."""
        if not keys:
            return
        try:
            await asyncio.wait_for(self.client.delete(*keys), CACHE_TIMEOUT)
        except Exception as e:  # noqa: BLE001
            self._cache_trip("apagar " + ",".join(keys), e)

    async def cache_evict_prefix(self, prefix: str) -> None:
        try:
            await asyncio.wait_for(self.delete_by_prefix(prefix), CACHE_TIMEOUT * 10)
        except Exception as e:  # noqa: BLE001
            self._cache_trip("apagar o prefixo " + prefix, e)
