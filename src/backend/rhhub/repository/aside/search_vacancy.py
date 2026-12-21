"""Tabela search_vacancy."""

from __future__ import annotations

from ..database.models import SearchVacancy
from .base import SHORT, BaseAside


class SearchVacancyAside(BaseAside):
    table = "search_vacancy"
    model = SearchVacancy
    ttl = SHORT

    async def add_many(self, search_id: int, items: list[dict]) -> list[SearchVacancy]:
        return await self._mutate(lambda: self.ops.add_many(search_id, items))

    async def find_by_search(self, search_id: int) -> list[SearchVacancy]:
        return await self._cached_list(self.query_key("search", search_id),
                                       lambda: self.ops.find_by_search(search_id))

    async def replace(self, search_id: int, items: list[dict]) -> list[SearchVacancy]:
        return await self._mutate(lambda: self.ops.replace(search_id, items))
