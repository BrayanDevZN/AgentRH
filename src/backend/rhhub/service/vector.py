"""Mantém as vagas no Qdrant. Quem muda a vaga só avisa (`VacancyIndexing`, em segundo plano, pelo Kafka); o consumer
faz o trabalho (`VacancyVectorService`)."""

from __future__ import annotations

import asyncio
import logging

log = logging.getLogger(__name__)


class VacancyIndexing:
    """Pede, sem esperar, para o consumer criar/atualizar/apagar a vaga no Qdrant. Se o aviso falhar, a vaga continua
    salva e o consumer acerta a diferença na próxima vez que subir (`VacancyVectorService.reconcile`)."""

    def __init__(self, publisher):
        self.publisher = publisher
        self._background: set[asyncio.Task] = set()

    def upsert(self, vacancy_id: int) -> None:
        self._enqueue("upsert", vacancy_id)

    def remove(self, vacancy_id: int) -> None:
        self._enqueue("delete", vacancy_id)

    def _enqueue(self, action: str, vacancy_id: int) -> None:
        async def publish():
            try:
                await self.publisher.publish(action, vacancy_id)
            except Exception as e:  # noqa: BLE001
                log.warning("Vaga %s: não foi possível avisar o Qdrant (%s): %r", vacancy_id, action, e)

        task = asyncio.get_running_loop().create_task(publish())
        self._background.add(task)
        task.add_done_callback(self._background.discard)


class VacancyVectorService:
    """O que o consumer faz com cada aviso."""

    def __init__(self, vacancies, store):
        self.vacancies, self.store = vacancies, store

    async def execute(self, action: str, vacancy_id: int) -> None:
        if action == "delete":
            await self.store.delete(vacancy_id)
            return
        vacancy = await self.vacancies.find_by_id(vacancy_id)
        if vacancy is None:  # foi apagada antes do aviso chegar
            await self.store.delete(vacancy_id)
            return
        await self.store.upsert(vacancy.id, vacancy.name, vacancy.description)

    async def reconcile(self) -> tuple[int, int]:
        """Põe no Qdrant as vagas que faltam e tira as que não existem mais. Devolve (adicionadas, removidas)."""
        existing = {v.id: v for v in await self.vacancies.find_all()}
        indexed = await self.store.ids()
        for vacancy_id in sorted(existing.keys() - indexed):
            vacancy = existing[vacancy_id]
            await self.store.upsert(vacancy.id, vacancy.name, vacancy.description)
        for vacancy_id in sorted(indexed - existing.keys()):
            await self.store.delete(vacancy_id)
        return len(existing.keys() - indexed), len(indexed - existing.keys())
