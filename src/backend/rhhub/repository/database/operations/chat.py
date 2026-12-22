"""Tabela chat."""

from __future__ import annotations

from sqlalchemy import func, select

from ..models import Chat
from .base import BaseOperations
from .logged import operation

CONTEXT_WINDOW = 5  # quantas trocas recentes a IA lê a cada resposta


class ChatOperations(BaseOperations):
    entity = "Mensagem do chat"
    not_found_message = "Mensagem não encontrada"
    fk_message = "Conversa não encontrada"

    @operation()
    async def create(self, chat: Chat) -> Chat:
        async with self.begin() as session:
            session.add(chat)
            await session.flush()
        self.log.info("Mensagem criada: id=%s conversa=%s", chat.id, chat.conversation_id)
        return chat

    @operation()
    async def find_by_id(self, id_: int) -> Chat | None:
        async with self.begin() as session:
            return await session.get(Chat, id_)

    @operation()
    async def find_by_conversation(self, conversation_id: int) -> list[Chat]:
        """Todas as trocas da conversa, da mais antiga para a mais nova."""
        async with self.begin() as session:
            query = select(Chat).where(Chat.conversation_id == conversation_id) \
                .order_by(Chat.created_at, Chat.id)
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def find_last(self, conversation_id: int, limit: int = CONTEXT_WINDOW) -> list[Chat]:
        """As últimas trocas (5, por padrão), na ordem em que aconteceram: a janela de contexto."""
        async with self.begin() as session:
            query = select(Chat).where(Chat.conversation_id == conversation_id) \
                .order_by(Chat.created_at.desc(), Chat.id.desc()).limit(limit)
            return list(reversed((await session.execute(query)).scalars().all()))

    @operation()
    async def count_by_conversation(self, conversation_id: int) -> int:
        async with self.begin() as session:
            query = select(func.count()).select_from(Chat).where(Chat.conversation_id == conversation_id)
            return (await session.execute(query)).scalar_one()

    @operation()
    async def find_ids(self) -> set[int]:
        """Os ids de todas as trocas (para acertar o Qdrant com o banco)."""
        async with self.begin() as session:
            return set((await session.execute(select(Chat.id))).scalars().all())

    @operation()
    async def find_by_ids(self, ids: list[int]) -> list[Chat]:
        if not ids:
            return []
        async with self.begin() as session:
            return list((await session.execute(select(Chat).where(Chat.id.in_(ids)).order_by(Chat.id))).scalars().all())

    @operation()
    async def delete_by_id(self, id_: int) -> bool:
        return await self._delete_by_id(Chat, id_)
