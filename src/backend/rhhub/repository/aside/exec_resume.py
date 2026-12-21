"""Tabela exec_resume."""

from __future__ import annotations

from datetime import datetime, timedelta

from ..database.models import ExecResume
from .base import BaseAside


class ExecResumeAside(BaseAside):
    table = "exec_resume"
    model = ExecResume
    ttl = timedelta(seconds=5)  # curto: se uma resposta velha entrar no cache, dura pouco

    async def add(self, execution_id: int, resume_id: int | None) -> ExecResume:
        return await self._mutate(lambda: self.ops.add(execution_id, resume_id))

    async def set_target(self, id_: int, resume_id: int) -> None:
        return await self._mutate(lambda: self.ops.set_target(id_, resume_id))

    async def has_pending(self, resume_id: int | None, since: datetime) -> bool:
        return await self._cached_value(self.query_key("pending", resume_id),
                                        lambda: self.ops.has_pending(resume_id, since), ttl=self.ttl)
