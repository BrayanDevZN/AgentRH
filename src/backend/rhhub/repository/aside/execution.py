"""Tabela execution."""

from __future__ import annotations

from ..database.models import Execution
from .base import BaseAside

PENDING_CACHES = ("cache:exec_vacancy:", "cache:exec_resume:", "cache:exec_company:")  # a resposta de "tem pendente?" muda junto


class ExecutionAside(BaseAside):
    table = "execution"
    model = Execution

    async def create(self, execution: Execution) -> Execution:
        return await self._create(lambda: self.ops.create(execution), also=PENDING_CACHES)

    async def finish(self, id_: int) -> None:
        return await self._mutate(lambda: self.ops.finish(id_), also=PENDING_CACHES)
