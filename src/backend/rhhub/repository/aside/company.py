"""Tabela companies."""

from __future__ import annotations

from ..database.models import Company
from .base import BaseAside, digest


class CompanyAside(BaseAside):
    table = "company"
    model = Company
    # apagar a empresa leva junto fotos, equipe, convites, vagas e candidaturas
    cascade = ("cache:company_photo:", "cache:company_member:", "cache:company_invitation:", "cache:vacancy:",
               "cache:vacancy_photo:", "cache:resume:", "cache:vacancy_invitation:")

    async def find_by_id(self, id_: int) -> Company | None:
        return await self._cached_one(self.id_key(id_), lambda: self.ops.find_by_id(id_))

    async def search(self, query: str | None, niche: str | None = None) -> list[Company]:
        return await self._cached_list(self.query_key("search", digest(query or ""), digest(niche or "")),
                                       lambda: self.ops.search(query, niche))

    async def niches(self) -> list[str]:
        return await self._cached_value(self.query_key("niches"), self.ops.niches)

    async def exists_by_name(self, name: str) -> bool:
        return await self._cached_value(self.query_key("exists_name", digest(name)),
                                        lambda: self.ops.exists_by_name(name))

    async def exists_by_cnpj(self, cnpj: str) -> bool:
        return await self._cached_value(self.query_key("exists_cnpj", digest(cnpj)),
                                        lambda: self.ops.exists_by_cnpj(cnpj))

    async def count_members(self, company_id: int) -> int:
        return await self._cached_value(self.query_key("members", company_id),
                                        lambda: self.ops.count_members(company_id))

    async def count_vacancies(self, company_id: int) -> int:
        return await self._cached_value(self.query_key("vacancies", company_id),
                                        lambda: self.ops.count_vacancies(company_id))

    async def save(self, company: Company) -> Company:
        """Cria (sem id) ou atualiza (com id)."""
        if company.id is None:
            return await self._create(lambda: self.ops.save(company))
        return await self._mutate(lambda: self.ops.save(company))

    async def delete_by_id(self, id_: int) -> bool:
        return await self._mutate(lambda: self.ops.delete_by_id(id_), also=self.cascade)
