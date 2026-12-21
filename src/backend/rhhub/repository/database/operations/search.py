"""Tabela search."""

from __future__ import annotations

from sqlalchemy import func, select, update

from ..models import Search, SearchType
from ..types import utcnow
from .base import BaseOperations
from .logged import operation


class SearchOperations(BaseOperations):
    entity = "Busca"
    not_found_message = "Busca não encontrada"
    fk_message = "Usuário não encontrado"

    @operation()
    async def create(self, search: Search) -> Search:
        async with self.begin() as session:
            session.add(search)
            await session.flush()
        self.log.info("Busca criada: id=%s usuário=%s tipo=%s", search.id, search.user_id, search.type.value)
        return search

    @operation()
    async def find_by_id(self, id_: int) -> Search | None:
        async with self.begin() as session:
            return await session.get(Search, id_)

    @operation()
    async def find_by_user(self, user_id: int) -> list[Search]:
        async with self.begin() as session:
            query = select(Search).where(Search.user_id == user_id) \
                .order_by(func.coalesce(Search.updated_at, Search.created_at).desc(), Search.id.desc())
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def delete_by_id(self, id_: int) -> bool:
        return await self._delete_by_id(Search, id_)

    @operation()
    async def find_by_source(self, user_id: int, type_: SearchType, source_id: int) -> Search | None:
        """A busca do usuário para esse currículo (type=vacancy) ou essa vaga (type=resume)."""
        column = Search.saved_resume_id if type_ == SearchType.VACANCY else Search.vacancy_id
        async with self.begin() as session:
            query = select(Search).where(Search.user_id == user_id, Search.type == type_, column == source_id)
            return (await session.execute(query)).scalars().first()

    @operation()
    async def touch(self, id_: int) -> None:
        """Marca a busca como atualizada agora."""
        async with self.begin() as session:
            await session.execute(update(Search).where(Search.id == id_).values(updated_at=utcnow()))
