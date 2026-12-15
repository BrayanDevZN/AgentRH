"""Tabela companies."""

from __future__ import annotations

from sqlalchemy import func, or_, select

from ..models import Company, CompanyMember, Vacancy
from .base import BaseOperations
from .logged import operation


class CompanyOperations(BaseOperations):
    entity = "Empresa"
    not_found_message = "Empresa não encontrada."
    fk_message = "Usuário não encontrado"
    conflict_default = "Já existe uma empresa com esse nome ou CNPJ."

    @operation()
    async def find_by_id(self, id_: int) -> Company | None:
        async with self.begin() as session:
            return await session.get(Company, id_)

    @operation()
    async def search(self, query: str | None, niche: str | None = None) -> list[Company]:
        """Busca pelo nome, nicho, cidade ou CNPJ (sem diferenciar maiúsculas); sem texto, lista todas por nome."""
        stmt = select(Company).order_by(Company.name)
        if query and query.strip():
            text = query.strip().lower()
            escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            pattern = f"%{escaped}%"
            clauses = [func.lower(Company.name).like(pattern, escape="\\"),
                       func.lower(Company.niche).like(pattern, escape="\\"),
                       func.lower(func.coalesce(Company.location, "")).like(pattern, escape="\\")]
            digits = "".join(ch for ch in text if ch.isdigit())
            if digits:
                clauses.append(Company.cnpj.like(f"%{digits}%"))
            stmt = stmt.where(or_(*clauses))
        if niche and niche.strip():
            stmt = stmt.where(func.lower(Company.niche) == niche.strip().lower())
        async with self.begin() as session:
            found = list((await session.execute(stmt)).scalars().all())
        self.log.debug("Busca de empresas (%r, %r): %d resultado(s)", query, niche, len(found))
        return found

    @operation()
    async def niches(self) -> list[str]:
        async with self.begin() as session:
            rows = await session.execute(select(Company.niche).distinct().order_by(Company.niche))
            return list(rows.scalars().all())

    @operation()
    async def exists_by_name(self, name: str) -> bool:
        async with self.begin() as session:
            query = select(Company.id).where(func.lower(Company.name) == name.lower()).limit(1)
            return (await session.execute(query)).first() is not None

    @operation()
    async def exists_by_cnpj(self, cnpj: str) -> bool:
        async with self.begin() as session:
            return (await session.execute(select(Company.id).where(Company.cnpj == cnpj).limit(1))).first() is not None

    @operation()
    async def count_members(self, company_id: int) -> int:
        async with self.begin() as session:
            query = select(func.count()).select_from(CompanyMember).where(CompanyMember.company_id == company_id)
            return (await session.execute(query)).scalar_one()

    @operation()
    async def count_vacancies(self, company_id: int) -> int:
        async with self.begin() as session:
            query = select(func.count()).select_from(Vacancy).where(Vacancy.company_id == company_id)
            return (await session.execute(query)).scalar_one()

    @operation()
    async def save(self, company: Company) -> Company:
        async with self.begin() as session:
            return await self._save(session, company, Company)

    @operation()
    async def delete_by_id(self, id_: int) -> bool:
        return await self._delete_by_id(Company, id_)
