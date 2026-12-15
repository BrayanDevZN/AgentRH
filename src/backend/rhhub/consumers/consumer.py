"""Consumer de um tópico: lê todas as partições (cada uma em ordem), entrega cada mensagem ao handler com repetições e,
esgotadas, grava na tabela dead_letters e publica no .DLT. O offset só avança depois que a mensagem foi tratada."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable

import exceptions as ex
from config.settings import Settings
from logs import log as _log
from repository.database.models import DeadLetter
from topics import KafkaTopics, connection_kwargs

log = _log.getChild("consumers.consumer")

RECONNECT_SECONDS = 5
DLQ_RETRY_SECONDS = 5
STOP_TIMEOUT = 5.0
POLL_MS = 1000
MAX_RECORDS = 50
MAX_POLL_INTERVAL_MS = 600_000  # a análise com IA pode demorar


def not_retryable(error: BaseException) -> bool:
    """Mensagem malformada ou e-mail inválido não melhora repetindo."""
    return isinstance(error, (ValueError, TypeError, ex.Invalid))


def dead_letter_of(topic: str, key, partition, offset, payload: str, error: BaseException, attempts: int) -> DeadLetter:
    kind = type(error)
    return DeadLetter(topic=topic, message_key=key, kafka_partition=partition, kafka_offset=offset, payload=payload,
                      error_type=f"{kind.__module__}.{kind.__qualname__}"[:255], error_message=str(error),
                      attempts=attempts)


class TopicConsumer:
    """`handler` recebe o corpo (texto) e levanta erro se falhar. `publisher.send(topic, key, payload, partition)`
    leva a mensagem morta ao .DLT. `dead_letter_aside` grava a falha."""

    def __init__(self, settings: Settings, topic: str, group: str, retries: int,
                 handler: Callable[[str], Awaitable[None]], dead_letter_aside, publisher,
                 topics: KafkaTopics | None = None):
        if not topic or not group or handler is None:
            log.critical("Consumer sem tópico, grupo ou handler")
            raise ex.ConfigurationError("TopicConsumer precisa de tópico, grupo e handler")
        self.settings, self.topic, self.group, self.retries = settings, topic, group, retries
        self.handler, self.dead_letters, self.publisher = handler, dead_letter_aside, publisher
        self.topics = topics or KafkaTopics.from_settings(settings)
        self.log = _log.getChild(f"consumers.{topic}")
        self._stop = asyncio.Event()

    def stop(self) -> None:
        self._stop.set()

    async def run(self) -> None:
        """Lê até `stop()`. Se o broker cair ou houver rebalance, reconecta sozinho."""
        from aiokafka import AIOKafkaConsumer

        while not self._stop.is_set():
            consumer = AIOKafkaConsumer(
                self.topic, group_id=self.group, enable_auto_commit=False, auto_offset_reset="earliest",
                max_poll_interval_ms=MAX_POLL_INTERVAL_MS, **connection_kwargs(self.settings))
            try:
                await consumer.start()
                self.log.info("Consumer %s começou a ler %s", self.group, self.topic)
                while not self._stop.is_set():
                    batches = await consumer.getmany(timeout_ms=POLL_MS, max_records=MAX_RECORDS)
                    if batches:
                        await asyncio.gather(*(self._partition(consumer, tp, msgs) for tp, msgs in batches.items()))
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001 - broker fora do ar, rebalance...
                self.log.warning("Consumer %s: %r. Reconectando em %d s", self.group, e, RECONNECT_SECONDS)
                await asyncio.sleep(RECONNECT_SECONDS)
            finally:
                try:
                    await asyncio.wait_for(consumer.stop(), STOP_TIMEOUT)
                except Exception as e:  # noqa: BLE001
                    self.log.debug("Falha ao parar o consumer %s: %r", self.group, e)
        self.log.info("Consumer %s parado", self.group)

    async def _partition(self, consumer, tp, messages) -> None:
        from aiokafka.structs import TopicPartition

        for message in messages:
            await self.process(message.value.decode(errors="replace") if message.value else "",
                               message.key.decode(errors="replace") if message.key else None,
                               message.partition, message.offset)
            await consumer.commit({TopicPartition(tp.topic, tp.partition): message.offset + 1})

    async def process(self, payload: str, key: str | None, partition: int | None, offset: int | None) -> None:
        """Roda o handler com as repetições (espera 2 s, 4 s, 8 s...); esgotadas, manda para a DLQ. Só volta quando a
        mensagem foi tratada, de um jeito ou de outro."""
        where = f"{self.topic}[{partition}@{offset}]"
        attempt = 0
        while True:
            self.log.info("Início: %s (tentativa %d)", where, attempt + 1)
            try:
                await self.handler(payload)
                self.log.info("Fim: %s", where)
                return
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001
                attempt += 1
                if not_retryable(error) or attempt > self.retries:
                    await self._recover(payload, key, partition, offset, error,
                                        1 if not_retryable(error) else self.retries + 1)
                    return
                wait = self.settings.kafka.retry_interval * (2 ** (attempt - 1))
                self.log.warning("Falhou: %s (tentativa %d): %r. Repetindo em %.0f s", where, attempt, error, wait)
                await asyncio.sleep(wait)

    async def _recover(self, payload, key, partition, offset, error, attempts: int) -> None:
        """Grava em dead_letters e publica no .DLT. Se falhar, repete até conseguir: o job nunca se perde. Se a falha
        já estava gravada (reprocessamento depois de cair no meio), só completa o .DLT."""
        failure = dead_letter_of(self.topic, key, partition, offset, payload, error, attempts)
        while True:
            try:
                saved = await self.dead_letters.find_by_origin(self.topic, partition, offset)
                if saved is None:
                    saved = await self.dead_letters.save(failure)
                await self.publisher.send(self.topics.dead_letter_of(self.topic), key, payload, partition)
                self.log.error("Job %s[%s@%s] foi para a DLQ (id %s): %r", self.topic, partition, offset, saved.id,
                               error)
                return
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                self.log.error("Não foi possível mandar %s[%s@%s] para a DLQ: %r. Tentando de novo em %d s",
                               self.topic, partition, offset, e, DLQ_RETRY_SECONDS)
                await asyncio.sleep(DLQ_RETRY_SECONDS)
