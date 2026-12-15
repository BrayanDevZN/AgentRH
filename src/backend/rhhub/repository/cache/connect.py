"""Conexão assíncrona com o Redis e teste dela."""

from __future__ import annotations

import redis.asyncio as aioredis

import exceptions as ex
from config.settings import Redis as RedisSettings
from config.settings import Settings
from logs import log as _log

log = _log.getChild("cache.connect")


class RedisConnection:
    def __init__(self, host: str = "localhost", port: int = 6379, password: str | None = None, timeout: float = 5.0):
        if not host or not host.strip():
            log.critical("REDIS_HOST vazio")
            raise ex.ConfigurationError("REDIS_HOST é obrigatório")
        if not 1 <= port <= 65535:
            log.critical("REDIS_PORT inválida: %s", port)
            raise ex.ConfigurationError(f"REDIS_PORT inválida: {port}")
        self.host, self.port = host.strip(), port
        try:
            # Host e porta sempre; a senha só entra se existir.
            self.client = aioredis.Redis(host=self.host, port=self.port,
                                         password=password.strip() if password and password.strip() else None,
                                         decode_responses=True, socket_timeout=timeout,
                                         socket_connect_timeout=timeout)
        except Exception as e:  # noqa: BLE001
            log.critical("Não foi possível criar o cliente do Redis: %r", e)
            raise ex.ConfigurationError(f"Não foi possível configurar o Redis: {e}") from e
        log.info("Cliente do Redis criado: %s:%s", self.host, self.port)

    @classmethod
    def from_settings(cls, settings: Settings | RedisSettings):
        redis = settings.redis if isinstance(settings, Settings) else settings
        return cls(redis.host, redis.port, redis.password if redis.has_password else None)

    async def test(self) -> None:
        """PING no Redis. Levanta ServiceUnavailable se ele não responde."""
        try:
            ok = bool(await self.client.ping())
        except Exception as e:  # noqa: BLE001 - rede, senha, Redis fora do ar
            log.error("Redis inacessível (%s:%s): %r", self.host, self.port, e)
            raise ex.ServiceUnavailable("Redis indisponível") from e
        if not ok:
            log.error("Redis respondeu ao PING de forma inesperada (%s:%s)", self.host, self.port)
            raise ex.ServiceUnavailable("Redis indisponível")
        log.info("Conexão com o Redis ok (%s:%s)", self.host, self.port)

    async def close(self) -> None:
        try:
            await self.client.aclose()
        except Exception as e:  # noqa: BLE001
            log.warning("Falha ao fechar a conexão com o Redis: %r", e)
            return
        log.info("Conexão com o Redis encerrada")
