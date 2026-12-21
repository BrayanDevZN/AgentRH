"""Tabela exec_company."""

from __future__ import annotations

from datetime import datetime, timedelta

from ..database.models import ExecCompany
from .base import BaseAside


class ExecCompanyAside(BaseAside):
    table = "exec_company"
    model = ExecCompany
    ttl = timedelta(seconds=5)  # curto: se uma resposta velha entrar no cache, dura pouco

    async def add(self, execution_id: int, company_id: int | None) -> ExecCompany:
        return await self._mutate(lambda: self.ops.add(execution_id, company_id))

    async def set_target(self, id_: int, company_id: int) -> None:
        return await self._mutate(lambda: self.ops.set_target(id_, company_id))

    async def has_pending(self, company_id: int | None, since: datetime) -> bool:
        return await self._cached_value(self.query_key("pending", company_id),
                                        lambda: self.ops.has_pending(company_id, since), ttl=self.ttl)
