"""Marca as alterações em andamento em vagas, candidaturas e empresas, e faz a leitura esperar por elas.

    async with execution.track(VACANCY, ExecutionType.UPDATE, vacancy_id):
        ...altera...

    await execution.wait(VACANCY, vacancy_id)  # antes de ler
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

import exceptions as ex
from logs import log as _log
from repository.database.models import Execution, ExecutionType

log = _log.getChild("service.execution")

VACANCY = "vacancy"
RESUME = "resume"
COMPANY = "company"
POLL_SECONDS = 1.0
STALE_AFTER = timedelta(seconds=30)  # execução pendente há mais que isso é de um processo que caiu: é ignorada
MAX_WAIT_SECONDS = 30.0              # alterações seguidas não prendem a leitura para sempre


class _Run:
    def __init__(self, links, link_id: int):
        self._links, self._link_id = links, link_id

    async def target(self, item_id: int) -> None:
        """Num insert, informa o id criado."""
        try:
            await self._links.set_target(self._link_id, item_id)
        except ex.AppException as e:  # o registro já foi criado: não vira erro para quem pediu
            log.warning("Não anotei o id %s na execução: %s", item_id, e.message)


class ExecutionGuard:
    def __init__(self, execution_aside, exec_vacancy_aside, exec_resume_aside, exec_company_aside):
        self.executions = execution_aside
        self.links = {VACANCY: exec_vacancy_aside, RESUME: exec_resume_aside, COMPANY: exec_company_aside}

    @asynccontextmanager
    async def track(self, kind: str, type_: ExecutionType, item_id: int | None = None) -> AsyncIterator[_Run]:
        """Abre a execução e a marca como terminada no fim, com sucesso ou com erro (antes de o erro subir)."""
        links = self.links[kind]
        execution = await self.executions.create(Execution(type=type_))
        try:
            link = await links.add(execution.id, item_id)
            yield _Run(links, link.id)
        finally:
            try:
                await self.executions.finish(execution.id)
            except ex.AppException as e:  # não esconde o erro da operação; a execução vence em STALE_AFTER
                log.error("Execução %s não foi marcada como terminada: %s", execution.id, e.message)

    async def wait(self, kind: str, item_id: int | None = None) -> None:
        """Espera enquanto houver alteração em andamento no registro (ou, sem id, em qualquer um desse tipo)."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + MAX_WAIT_SECONDS
        while await self.links[kind].has_pending(item_id, datetime.now(timezone.utc) - STALE_AFTER):
            if loop.time() >= deadline:
                log.warning("Espera de %s %s passou de %.0f s: lendo mesmo assim", kind, item_id, MAX_WAIT_SECONDS)
                return
            await asyncio.sleep(POLL_SECONDS)
