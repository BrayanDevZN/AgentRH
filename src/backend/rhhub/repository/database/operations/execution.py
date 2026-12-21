"""Tabela execution."""

from __future__ import annotations

from sqlalchemy import update

from ..models import Execution
from .base import BaseOperations
from .logged import operation


class ExecutionOperations(BaseOperations):
    entity = "Execução"

    @operation()
    async def create(self, execution: Execution) -> Execution:
        async with self.begin() as session:
            session.add(execution)
            await session.flush()
        return execution

    @operation()
    async def finish(self, id_: int) -> None:
        async with self.begin() as session:
            await session.execute(update(Execution).where(Execution.id == id_).values(finish=True))
