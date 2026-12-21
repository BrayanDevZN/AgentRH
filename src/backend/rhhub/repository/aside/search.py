"""Tabela search."""

from __future__ import annotations

from ..database.models import Search, SearchType
from .base import SHORT, BaseAside


class SearchAside(BaseAside):
    table = "search"
    model = Search
    ttl = SHORT

    async def create(self, search: Search) -> Search:
        return await self._create(lambda: self.ops.create(search))

    async def find_by_id(self, id_: int) -> Search | None:
        return await self._cached_one(self.id_key(id_), lambda: self.ops.find_by_id(id_))

    async def find_by_user(self, user_id: int) -> list[Search]:
        return await self._cached_list(self.query_key("user", user_id), lambda: self.ops.find_by_user(user_id))

    async def delete_by_id(self, id_: int) -> bool:
        # apagar a busca leva os itens dela (cascata)
        return await self._mutate(lambda: self.ops.delete_by_id(id_),
                                  also=("cache:search_vacancy:", "cache:search_resume:"))

    async def find_by_source(self, user_id: int, type_: SearchType, source_id: int) -> Search | None:
        return await self._cached_one(self.query_key("source", user_id, type_.value, source_id),
                                      lambda: self.ops.find_by_source(user_id, type_, source_id))

    async def touch(self, id_: int) -> None:
        return await self._mutate(lambda: self.ops.touch(id_))
