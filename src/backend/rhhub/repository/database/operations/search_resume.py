"""Tabela search_resume."""

from __future__ import annotations

from sqlalchemy import delete, select

from ..models import SearchResume
from .base import BaseOperations
from .logged import operation


class SearchResumeOperations(BaseOperations):
    entity = "Currículo da busca"
    fk_message = "Busca ou currículo não encontrado(a)"
    conflict_default = "Currículo já está nessa busca"

    @operation()
    async def add_many(self, search_id: int, items: list[dict]) -> list[SearchResume]:
        """Grava todos de uma vez, numa transação só. Cada item: {"saved_resume_id", "score"}."""
        rows = [SearchResume(search_id=search_id, saved_resume_id=item["saved_resume_id"], score=item["score"]) for item in items]
        async with self.begin() as session:
            session.add_all(rows)
            await session.flush()
        self.log.info("%d registro(s) gravados na busca %s", len(rows), search_id)
        return rows

    @operation()
    async def find_by_search(self, search_id: int) -> list[SearchResume]:
        async with self.begin() as session:
            query = select(SearchResume).where(SearchResume.search_id == search_id).order_by(SearchResume.id)
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def replace(self, search_id: int, items: list[dict]) -> list[SearchResume]:
        """Troca os itens da busca pelos novos, numa transação só. Cada item: {"saved_resume_id", "score"}."""
        rows = [SearchResume(search_id=search_id, saved_resume_id=item["saved_resume_id"], score=item["score"]) for item in items]
        async with self.begin() as session:
            await session.execute(delete(SearchResume).where(SearchResume.search_id == search_id))
            session.add_all(rows)
            await session.flush()
        self.log.info("Busca %s atualizada com %d registro(s)", search_id, len(rows))
        return rows
