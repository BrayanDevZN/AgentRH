"""Tabela exec_resume."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update

from ..models import ExecResume, Execution
from .base import BaseOperations
from .logged import operation


class ExecResumeOperations(BaseOperations):
    entity = "Candidatura em execução"
    fk_message = "Execução não encontrada"

    @operation()
    async def add(self, execution_id: int, resume_id: int | None) -> ExecResume:
        row = ExecResume(execution_id=execution_id, resume_id=resume_id)
        async with self.begin() as session:
            session.add(row)
            await session.flush()
        return row

    @operation()
    async def set_target(self, id_: int, resume_id: int) -> None:
        async with self.begin() as session:
            await session.execute(update(ExecResume).where(ExecResume.id == id_).values(resume_id=resume_id))

    @operation()
    async def has_pending(self, resume_id: int | None, since: datetime) -> bool:
        """Há alteração não terminada, começada depois de `since`? Sem id, vale para qualquer registro."""
        query = select(ExecResume.id).join(Execution, Execution.id == ExecResume.execution_id).where(
            Execution.finish.is_(False), Execution.created_at > since)
        if resume_id is not None:
            query = query.where(ExecResume.resume_id == resume_id)
        async with self.begin() as session:
            return (await session.execute(query.limit(1))).first() is not None
