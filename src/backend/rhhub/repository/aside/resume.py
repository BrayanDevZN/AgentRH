"""Tabela resumes (candidaturas). O arquivo do currículo nunca vai para o cache."""

from __future__ import annotations

from ..database.models import Resume, ResumeStatus
from .base import SHORT, BaseAside

VACANCY_COUNTS = ("cache:vacancy:q:",)  # o número de candidatos da vaga muda


class ResumeAside(BaseAside):
    table = "resume"
    model = Resume
    ttl = SHORT  # o status muda a todo instante (análise, etapas)
    exclude = ("file",)

    async def find_by_id(self, id_: int) -> Resume | None:
        return await self._cached_one(self.id_key(id_), lambda: self.ops.find_by_id(id_))

    async def find_by_user_id(self, user_id: int) -> list[Resume]:
        return await self._cached_list(self.query_key("user", user_id), lambda: self.ops.find_by_user_id(user_id))

    async def find_all(self, status: ResumeStatus | None = None, vacancy_id: int | None = None) -> list[Resume]:
        return await self._cached_list(self.query_key("all", status.value if status else "-", vacancy_id or "-"),
                                       lambda: self.ops.find_all(status, vacancy_id))

    async def exists_by_user_id_and_vacancy_id(self, user_id: int, vacancy_id: int) -> bool:
        return await self._cached_value(self.query_key("exists", user_id, vacancy_id),
                                        lambda: self.ops.exists_by_user_id_and_vacancy_id(user_id, vacancy_id))

    async def find_file(self, id_: int) -> tuple[bytes, str, str] | None:
        """Sem cache: é o arquivo inteiro."""
        return await self.ops.find_file(id_)

    async def create(self, resume: Resume) -> Resume:
        return await self._create(lambda: self.ops.create(resume), also=VACANCY_COUNTS)

    async def update_result(self, id_: int, status: ResumeStatus, reason: str | None) -> Resume:
        return await self._mutate(lambda: self.ops.update_result(id_, status, reason))

    async def update_stage(self, id_: int, stage: str) -> Resume:
        return await self._mutate(lambda: self.ops.update_stage(id_, stage))

    async def delete_by_id(self, id_: int) -> bool:
        return await self._mutate(lambda: self.ops.delete_by_id(id_), also=VACANCY_COUNTS)
