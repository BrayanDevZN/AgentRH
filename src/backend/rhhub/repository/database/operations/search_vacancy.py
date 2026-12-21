"""Tabela search_vacancy."""

from __future__ import annotations

from sqlalchemy import delete, select

from ..models import SearchVacancy
from .base import BaseOperations
from .logged import operation


class SearchVacancyOperations(BaseOperations):
    entity = "Vaga da busca"
    fk_message = "Busca ou vaga não encontrado(a)"
    conflict_default = "Vaga já está nessa busca"

    @operation()
    async def add_many(self, search_id: int, items: list[dict]) -> list[SearchVacancy]:
        """Grava todos de uma vez, numa transação só. Cada item: {"vacancy_id", "score"}."""
        rows = [SearchVacancy(search_id=search_id, vacancy_id=item["vacancy_id"], score=item["score"]) for item in items]
        async with self.begin() as session:
            session.add_all(rows)
            await session.flush()
        self.log.info("%d registro(s) gravados na busca %s", len(rows), search_id)
        return rows

    @operation()
    async def find_by_search(self, search_id: int) -> list[SearchVacancy]:
        async with self.begin() as session:
            query = select(SearchVacancy).where(SearchVacancy.search_id == search_id).order_by(SearchVacancy.id)
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def replace(self, search_id: int, items: list[dict]) -> list[SearchVacancy]:
        """Troca os itens da busca pelos novos, numa transação só. Cada item: {"vacancy_id", "score"}."""
        rows = [SearchVacancy(search_id=search_id, vacancy_id=item["vacancy_id"], score=item["score"]) for item in items]
        async with self.begin() as session:
            await session.execute(delete(SearchVacancy).where(SearchVacancy.search_id == search_id))
            session.add_all(rows)
            await session.flush()
        self.log.info("Busca %s atualizada com %d registro(s)", search_id, len(rows))
        return rows
