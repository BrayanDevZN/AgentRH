"""Tabela exec_company."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select, update

from ..models import ExecCompany, Execution
from .base import BaseOperations
from .logged import operation


class ExecCompanyOperations(BaseOperations):
    entity = "Empresa em execução"
    fk_message = "Execução não encontrada"

    @operation()
    async def add(self, execution_id: int, company_id: int | None) -> ExecCompany:
        row = ExecCompany(execution_id=execution_id, company_id=company_id)
        async with self.begin() as session:
            session.add(row)
            await session.flush()
        return row

    @operation()
    async def set_target(self, id_: int, company_id: int) -> None:
        async with self.begin() as session:
            await session.execute(update(ExecCompany).where(ExecCompany.id == id_).values(company_id=company_id))

    @operation()
    async def has_pending(self, company_id: int | None, since: datetime) -> bool:
        """Há alteração não terminada, começada depois de `since`? Sem id, vale para qualquer registro."""
        query = select(ExecCompany.id).join(Execution, Execution.id == ExecCompany.execution_id).where(
            Execution.finish.is_(False), Execution.created_at > since)
        if company_id is not None:
            query = query.where(ExecCompany.company_id == company_id)
        async with self.begin() as session:
            return (await session.execute(query.limit(1))).first() is not None
