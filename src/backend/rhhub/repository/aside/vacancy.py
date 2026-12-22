"""Tabela vacancies."""

from __future__ import annotations

from ..database.models import Vacancy
from .base import BaseAside, digest

COMPANY_COUNTS = ("cache:company:q:",)  # o número de vagas da empresa muda


class VacancyAside(BaseAside):
    table = "vacancy"
    model = Vacancy
    # apagar a vaga leva junto foto, local, candidaturas e convites
    cascade = ("cache:vacancy_photo:", "cache:location:", "cache:resume:", "cache:vacancy_invitation:", *COMPANY_COUNTS)

    async def find_by_id(self, id_: int) -> Vacancy | None:
        return await self._cached_one(self.id_key(id_), lambda: self.ops.find_by_id(id_))

    async def find_all(self) -> list[Vacancy]:
        return await self._cached_list(self.query_key("all"), self.ops.find_all)

    async def find_by_company(self, company_id: int) -> list[Vacancy]:
        return await self._cached_list(self.query_key("company", company_id),
                                       lambda: self.ops.find_by_company(company_id))

    async def exists_by_name(self, name: str, company_id: int | None = None) -> bool:
        return await self._cached_value(self.query_key("exists_name", digest(name), company_id or 0),
                                        lambda: self.ops.exists_by_name(name, company_id))

    async def count_applicants(self, vacancy_id: int) -> int:
        return await self._cached_value(self.query_key("applicants", vacancy_id),
                                        lambda: self.ops.count_applicants(vacancy_id))

    async def save(self, vacancy: Vacancy) -> Vacancy:
        """Cria (sem id) ou atualiza (com id)."""
        if vacancy.id is None:
            return await self._create(lambda: self.ops.save(vacancy), also=COMPANY_COUNTS)
        return await self._mutate(lambda: self.ops.save(vacancy), also=COMPANY_COUNTS)

    async def delete_by_id(self, id_: int) -> bool:
        return await self._mutate(lambda: self.ops.delete_by_id(id_), also=self.cascade)
