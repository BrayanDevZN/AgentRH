"""Produtor do Kafka: publica e só termina quando o broker confirma (acks=all). Sobe sob demanda, na primeira mensagem."""

from __future__ import annotations

import asyncio

import exceptions as ex
from config.settings import Settings
from logs import log as _log
from topics import connection_kwargs

log = _log.getChild("producer.kafka")

REQUEST_TIMEOUT_MS = 8_000
START_TIMEOUT = 5.0
SEND_TIMEOUT = 12.0
STOP_TIMEOUT = 5.0
IDLE_MS = 30_000


class KafkaProducer:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._producer = None
        self._lock = asyncio.Lock()

    async def _get(self):
        async with self._lock:
            if self._producer is None:
                from aiokafka import AIOKafkaProducer

                producer = AIOKafkaProducer(
                    acks="all", enable_idempotence=True, request_timeout_ms=REQUEST_TIMEOUT_MS,
                    connections_max_idle_ms=IDLE_MS, **connection_kwargs(self.settings))
                await asyncio.wait_for(producer.start(), START_TIMEOUT)
                self._producer = producer
                log.info("Produtor do Kafka conectado")
            return self._producer

    async def send(self, topic: str, key: str | None, payload: str, partition: int | None = None) -> None:
        """Envia e espera a confirmação. Se falhar, fecha a conexão (a próxima mensagem abre outra) e levanta
        ServiceUnavailable."""
        if not topic:
            raise ex.Invalid("Tópico não informado")
        log.info("Início: envio para %s (chave=%s)", topic, key)
        try:
            producer = await self._get()
            await asyncio.wait_for(
                await producer.send(topic, value=payload.encode(), key=key.encode() if key else None,
                                    partition=partition), SEND_TIMEOUT)
        except ex.AppException:
            raise
        except Exception as e:  # noqa: BLE001 - broker fora do ar, timeout, rede
            log.error("Falhou: envio para %s: %r", topic, e)
            await self.close()
            raise ex.ServiceUnavailable("Kafka indisponível: não foi possível enviar a mensagem") from e
        log.info("Fim: envio para %s (chave=%s)", topic, key)

    async def close(self) -> None:
        producer, self._producer = self._producer, None
        if producer is not None:
            try:
                await asyncio.wait_for(producer.stop(), STOP_TIMEOUT)
                log.info("Produtor do Kafka fechado")
            except Exception as e:  # noqa: BLE001
                log.debug("Falha ao fechar o produtor: %r", e)
