"""Tabela dead_letters (DLQ do Kafka)."""

from __future__ import annotations

from ..database.models import DeadLetter, DeadLetterStatus
from .base import BaseAside


class DeadLetterAside(BaseAside):
    table = "dead_letter"
    model = DeadLetter

    async def find_by_origin(self, topic: str, partition: int | None, offset: int | None) -> DeadLetter | None:
        return await self._cached_one(self.key("origin", topic, partition, offset),
                                      lambda: self.ops.find_by_origin(topic, partition, offset))

    async def find_by_id(self, id_: int) -> DeadLetter | None:
        return await self._cached_one(self.id_key(id_), lambda: self.ops.find_by_id(id_))

    async def find_by_key(self, topic: str, key: str) -> list[DeadLetter]:
        return await self._cached_list(self.query_key("key", topic, key), lambda: self.ops.find_by_key(topic, key))

    async def find_all(self, status: DeadLetterStatus | None = None) -> list[DeadLetter]:
        return await self._cached_list(self.query_key("all", status.value if status else "-"),
                                       lambda: self.ops.find_all(status))

    async def save(self, letter: DeadLetter) -> DeadLetter:
        """Grava a mensagem (ou devolve a que já estava lá) e guarda no cache."""
        return await self._create(lambda: self.ops.save(letter))

    async def mark_resolved(self, id_: int) -> DeadLetter:
        return await self._mutate(lambda: self.ops.mark_resolved(id_))
