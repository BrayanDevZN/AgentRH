"""Tabela exec_vacancy."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update

from ..models import ExecVacancy, Execution
from .base import BaseOperations
from .logged import operation


class ExecVacancyOperations(BaseOperations):
    entity = "Vaga em execução"
    fk_message = "Execução não encontrada"

    @operation()
    async def add(self, execution_id: int, vacancy_id: int | None) -> ExecVacancy:
        row = ExecVacancy(execution_id=execution_id, vacancy_id=vacancy_id)
        async with self.begin() as session:
            session.add(row)
            await session.flush()
        return row

    @operation()
    async def set_target(self, id_: int, vacancy_id: int) -> None:
        async with self.begin() as session:
            await session.execute(update(ExecVacancy).where(ExecVacancy.id == id_).values(vacancy_id=vacancy_id))

    @operation()
    async def has_pending(self, vacancy_id: int | None, since: datetime) -> bool:
        """Há alteração não terminada, começada depois de `since`? Sem id, vale para qualquer registro."""
        query = select(ExecVacancy.id).join(Execution, Execution.id == ExecVacancy.execution_id).where(
            Execution.finish.is_(False), Execution.created_at > since)
        if vacancy_id is not None:
            query = query.where(ExecVacancy.vacancy_id == vacancy_id)
        async with self.begin() as session:
            return (await session.execute(query.limit(1))).first() is not None
