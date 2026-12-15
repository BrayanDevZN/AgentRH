"""Tabela dead_letters (DLQ do Kafka)."""

from __future__ import annotations

from sqlalchemy import select

import exceptions as ex

from ..models import DeadLetter, DeadLetterStatus
from ..types import utcnow
from .base import BaseOperations
from .logged import operation


class DeadLetterOperations(BaseOperations):
    entity = "Mensagem da DLQ"
    not_found_message = "Registro da DLQ não encontrado"
    conflict_default = "Essa mensagem já está na DLQ"

    @operation()
    async def save(self, letter: DeadLetter) -> DeadLetter:
        """Grava a mensagem. Se a mesma (tópico, partição, offset) já estiver lá, devolve a existente."""
        existing = await self.find_by_origin(letter.topic, letter.kafka_partition, letter.kafka_offset)
        if existing is not None:
            self.log.info("Mensagem já estava na DLQ: id=%s", existing.id)
            return existing
        try:
            async with self.begin() as session:
                session.add(letter)
                await session.flush()
        except ex.Conflict:  # outro processo gravou entre a leitura e a escrita
            existing = await self.find_by_origin(letter.topic, letter.kafka_partition, letter.kafka_offset)
            if existing is None:
                raise
            return existing
        self.log.warning("Mensagem enviada para a DLQ: id=%s tópico=%s erro=%s", letter.id, letter.topic,
                         letter.error_type)
        return letter

    @operation()
    async def find_by_origin(self, topic: str, partition: int | None, offset: int | None) -> DeadLetter | None:
        async with self.begin() as session:
            query = select(DeadLetter).where(DeadLetter.topic == topic, DeadLetter.kafka_partition == partition,
                                             DeadLetter.kafka_offset == offset)
            return (await session.execute(query)).scalars().first()

    @operation()
    async def find_by_id(self, id_: int) -> DeadLetter | None:
        async with self.begin() as session:
            return await session.get(DeadLetter, id_)

    @operation()
    async def find_by_key(self, topic: str, key: str) -> list[DeadLetter]:
        async with self.begin() as session:
            query = select(DeadLetter).where(DeadLetter.topic == topic, DeadLetter.message_key == key) \
                .order_by(DeadLetter.created_at.desc(), DeadLetter.id.desc())
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def find_all(self, status: DeadLetterStatus | None = None) -> list[DeadLetter]:
        query = select(DeadLetter).order_by(DeadLetter.created_at.desc(), DeadLetter.id.desc())
        if status is not None:
            query = query.where(DeadLetter.status == status)
        async with self.begin() as session:
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def mark_resolved(self, id_: int) -> DeadLetter:
        async with self.begin() as session:
            letter = await session.get(DeadLetter, id_)
            if letter is None:
                self.log.warning("Registro da DLQ %s não existe", id_)
                raise ex.NotFound(self.not_found_message)
            letter.status, letter.resolved_at = DeadLetterStatus.RESOLVED, utcnow()
        self.log.info("Registro da DLQ %s resolvido", id_)
        return letter
