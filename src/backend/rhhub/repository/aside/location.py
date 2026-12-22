"""Tabela locations."""

from __future__ import annotations

from ..database.models import Location
from .base import BaseAside


class LocationAside(BaseAside):
    table = "location"
    model = Location

    async def find_by_vacancy(self, vacancy_id: int) -> Location | None:
        return await self._cached_one(self.id_key(vacancy_id), lambda: self.ops.find_by_vacancy(vacancy_id))

    async def find_all(self) -> list[Location]:
        return await self._cached_list(self.query_key("all"), self.ops.find_all)

    async def save(self, location: Location) -> Location:
        return await self._mutate(lambda: self.ops.save(location))

    async def delete_by_vacancy(self, vacancy_id: int) -> bool:
        return await self._mutate(lambda: self.ops.delete_by_vacancy(vacancy_id))
