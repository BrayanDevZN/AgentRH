"""Tabela locations."""

from __future__ import annotations

from sqlalchemy import delete, select

from ..models import Location
from .base import BaseOperations
from .logged import operation

FIELDS = ("state", "city", "ibge_id", "neighborhood", "street", "number", "zip_code", "complement")


class LocationOperations(BaseOperations):
    entity = "Local da vaga"
    not_found_message = "Local da vaga não encontrado"
    fk_message = "Vaga não encontrada"
    conflict_default = "A vaga já tem um local"

    @operation()
    async def find_by_vacancy(self, vacancy_id: int) -> Location | None:
        async with self.begin() as session:
            query = select(Location).where(Location.vacancy_id == vacancy_id)
            return (await session.execute(query)).scalar_one_or_none()

    @operation()
    async def find_all(self) -> list[Location]:
        async with self.begin() as session:
            return list((await session.execute(select(Location).order_by(Location.id))).scalars().all())

    @operation()
    async def save(self, location: Location) -> Location:
        """Grava o local da vaga: cria se não tem, troca os dados se já tem (um por vaga)."""
        async with self.begin() as session:
            query = select(Location).where(Location.vacancy_id == location.vacancy_id)
            current = (await session.execute(query)).scalar_one_or_none()
            if current is None:
                session.add(location)
                await session.flush()
                self.log.info("%s criado: vaga=%s", self.entity, location.vacancy_id)
                return location
            for field in FIELDS:
                setattr(current, field, getattr(location, field))
            await session.flush()
            self.log.info("%s atualizado: vaga=%s", self.entity, location.vacancy_id)
            return current

    @operation()
    async def delete_by_vacancy(self, vacancy_id: int) -> bool:
        async with self.begin() as session:
            result = await session.execute(delete(Location).where(Location.vacancy_id == vacancy_id))
        self.log.info("%s apagado: vaga=%s (%d)", self.entity, vacancy_id, result.rowcount)
        return result.rowcount > 0
