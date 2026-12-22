"""Tabela conversation."""

from __future__ import annotations

from sqlalchemy import select, update

import exceptions as ex

from ..models import Conversation
from .base import BaseOperations
from .logged import operation


class ConversationOperations(BaseOperations):
    entity = "Conversa"
    not_found_message = "Conversa não encontrada"
    fk_message = "Usuário não encontrado"

    @operation()
    async def create(self, conversation: Conversation) -> Conversation:
        async with self.begin() as session:
            session.add(conversation)
            await session.flush()
        self.log.info("Conversa criada: id=%s usuário=%s", conversation.id, conversation.user_id)
        return conversation

    @operation()
    async def find_by_id(self, id_: int) -> Conversation | None:
        async with self.begin() as session:
            return await session.get(Conversation, id_)

    @operation()
    async def find_by_user(self, user_id: int) -> list[Conversation]:
        """As conversas da pessoa, da mais recente para a mais antiga."""
        async with self.begin() as session:
            query = select(Conversation).where(Conversation.user_id == user_id) \
                .order_by(Conversation.created_at.desc(), Conversation.id.desc())
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def rename(self, id_: int, name: str) -> None:
        async with self.begin() as session:
            result = await session.execute(update(Conversation).where(Conversation.id == id_).values(name=name))
        if result.rowcount == 0:
            self.log.warning("%s id=%s não existe: nada renomeado", self.entity, id_)
            raise ex.NotFound(self.not_found_message)
        self.log.info("%s renomeada: id=%s", self.entity, id_)

    @operation()
    async def delete_by_id(self, id_: int) -> bool:
        return await self._delete_by_id(Conversation, id_)

