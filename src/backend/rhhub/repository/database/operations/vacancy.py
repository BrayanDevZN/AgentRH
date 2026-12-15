"""Tabela vacancies."""

from __future__ import annotations

from sqlalchemy import func, select

from ..models import Resume, Vacancy
from .base import BaseOperations
from .logged import operation


class VacancyOperations(BaseOperations):
    entity = "Vaga"
    not_found_message = "Vaga não encontrada"
    fk_message = "Empresa ou usuário não encontrados"
    conflict_default = "Já existe uma vaga com esse nome"

    @operation()
    async def find_by_id(self, id_: int) -> Vacancy | None:
        async with self.begin() as session:
            return await session.get(Vacancy, id_)

    @operation()
    async def find_all(self) -> list[Vacancy]:
        async with self.begin() as session:
            query = select(Vacancy).order_by(Vacancy.created_at.desc(), Vacancy.id.desc())
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def find_by_company(self, company_id: int) -> list[Vacancy]:
        async with self.begin() as session:
            query = select(Vacancy).where(Vacancy.company_id == company_id) \
                .order_by(Vacancy.created_at.desc(), Vacancy.id.desc())
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def exists_by_name(self, name: str, company_id: int | None = None) -> bool:
        """O nome é único dentro da empresa (e entre as vagas sem empresa)."""
        async with self.begin() as session:
            query = select(Vacancy.id).where(Vacancy.name == name,
                                             func.coalesce(Vacancy.company_id, 0) == (company_id or 0)).limit(1)
            return (await session.execute(query)).first() is not None

    @operation()
    async def count_applicants(self, vacancy_id: int) -> int:
        async with self.begin() as session:
            query = select(func.count()).select_from(Resume).where(Resume.vacancy_id == vacancy_id)
            return (await session.execute(query)).scalar_one()

    @operation()
    async def save(self, vacancy: Vacancy) -> Vacancy:
        async with self.begin() as session:
            return await self._save(session, vacancy, Vacancy)

    @operation()
    async def delete_by_id(self, id_: int) -> bool:
        return await self._delete_by_id(Vacancy, id_)
