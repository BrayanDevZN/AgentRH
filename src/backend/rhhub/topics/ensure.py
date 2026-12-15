"""Conferência e criação dos tópicos. O broker roda com a criação automática desligada, então quem sobe cria os que
faltarem. É idempotente: rodar de novo não muda nada."""

from __future__ import annotations

import asyncio

import exceptions as ex
from config.settings import Settings
from logs import log as _log

from .connection import connection_kwargs
from .names import KafkaTopics

log = _log.getChild("topics.ensure")

ADMIN_TIMEOUT = 8.0
CLOSE_TIMEOUT = 5.0
REPLICATION_FACTOR = 1
SCHEDULE_SECONDS = 60


class TopicEnsurer:
    def __init__(self, settings: Settings, topics: KafkaTopics | None = None):
        self.settings = settings
        self.topics = topics or KafkaTopics.from_settings(settings)

    async def _admin(self):
        from aiokafka.admin import AIOKafkaAdminClient

        admin = AIOKafkaAdminClient(request_timeout_ms=int(ADMIN_TIMEOUT * 1000),
                                    **connection_kwargs(self.settings))
        try:
            await asyncio.wait_for(admin.start(), ADMIN_TIMEOUT)
        except Exception as e:  # noqa: BLE001 - broker fora do ar, senha, rede
            await self._close(admin)
            log.error("Kafka inacessível: %r", e)
            raise ex.ServiceUnavailable("Kafka indisponível") from e
        return admin

    @staticmethod
    async def _close(admin) -> None:
        try:
            await asyncio.wait_for(admin.close(), CLOSE_TIMEOUT)
        except Exception as e:  # noqa: BLE001
            log.debug("Falha ao fechar o cliente admin do Kafka: %r", e)

    async def existing(self) -> set[str]:
        """Os tópicos que já existem no broker."""
        admin = await self._admin()
        try:
            return set(await asyncio.wait_for(admin.list_topics(), ADMIN_TIMEOUT))
        except Exception as e:  # noqa: BLE001
            log.error("Não foi possível listar os tópicos: %r", e)
            raise ex.ServiceUnavailable("Kafka indisponível") from e
        finally:
            await self._close(admin)

    async def missing(self) -> list[str]:
        existing = await self.existing()
        return [name for name in self.topics.all if name not in existing]

    async def test(self) -> None:
        """Conecta ao Kafka e lista os tópicos. Levanta ServiceUnavailable se não responde."""
        await self.existing()
        log.info("Conexão com o Kafka ok")

    async def ensure(self) -> list[str]:
        """Cria os tópicos que faltam (e os .DLT deles). Devolve os nomes criados."""
        from aiokafka.admin import NewTopic
        from aiokafka.errors import TopicAlreadyExistsError

        log.info("Conferindo os tópicos: %s", ", ".join(self.topics.all))
        admin = await self._admin()
        try:
            existing = set(await asyncio.wait_for(admin.list_topics(), ADMIN_TIMEOUT))
            missing = [name for name in self.topics.all if name not in existing]
            if not missing:
                log.info("Tópicos em dia: nada a criar")
                return []
            try:
                await asyncio.wait_for(admin.create_topics(
                    [NewTopic(name, self.topics.partitions, REPLICATION_FACTOR) for name in missing]), ADMIN_TIMEOUT)
            except TopicAlreadyExistsError:  # outro processo criou primeiro
                log.info("Os tópicos já tinham sido criados por outro processo")
                return []
            log.info("Tópicos criados (%d partições cada): %s", self.topics.partitions, ", ".join(missing))
            return missing
        except ex.AppException:
            raise
        except Exception as e:  # noqa: BLE001
            log.error("Não foi possível criar os tópicos: %r", e)
            raise ex.ServiceUnavailable("Não foi possível criar os tópicos do Kafka") from e
        finally:
            await self._close(admin)

    async def run(self) -> None:
        """Confere os tópicos de tempos em tempos (para o consumer, que roda sempre). Falha não derruba o laço."""
        while True:
            try:
                await self.ensure()
            except ex.AppException as e:
                log.warning("Não foi possível conferir os tópicos do Kafka: %s", e.message)
            await asyncio.sleep(SCHEDULE_SECONDS)
