"""Tabela exec_vacancy."""

from __future__ import annotations

from datetime import datetime, timedelta

from ..database.models import ExecVacancy
from .base import BaseAside


class ExecVacancyAside(BaseAside):
    table = "exec_vacancy"
    model = ExecVacancy
    ttl = timedelta(seconds=5)  # curto: se uma resposta velha entrar no cache, dura pouco

    async def add(self, execution_id: int, vacancy_id: int | None) -> ExecVacancy:
        return await self._mutate(lambda: self.ops.add(execution_id, vacancy_id))

    async def set_target(self, id_: int, vacancy_id: int) -> None:
        return await self._mutate(lambda: self.ops.set_target(id_, vacancy_id))

    async def has_pending(self, vacancy_id: int | None, since: datetime) -> bool:
        return await self._cached_value(self.query_key("pending", vacancy_id),
                                        lambda: self.ops.has_pending(vacancy_id, since), ttl=self.ttl)
