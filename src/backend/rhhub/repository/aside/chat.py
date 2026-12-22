"""Tabela chat."""

from __future__ import annotations

from ..database.models import Chat
from ..database.operations.chat import CONTEXT_WINDOW
from .base import SHORT, BaseAside


class ChatAside(BaseAside):
    table = "chat"
    model = Chat
    ttl = SHORT

    async def create(self, chat: Chat) -> Chat:
        return await self._create(lambda: self.ops.create(chat))

    async def find_by_id(self, id_: int) -> Chat | None:
        return await self._cached_one(self.id_key(id_), lambda: self.ops.find_by_id(id_))

    async def find_by_conversation(self, conversation_id: int) -> list[Chat]:
        return await self._cached_list(self.query_key("conversation", conversation_id),
                                       lambda: self.ops.find_by_conversation(conversation_id))

    async def find_last(self, conversation_id: int, limit: int = CONTEXT_WINDOW) -> list[Chat]:
        return await self._cached_list(self.query_key("last", conversation_id, limit),
                                       lambda: self.ops.find_last(conversation_id, limit))

    async def count_by_conversation(self, conversation_id: int) -> int:
        return await self._cached_value(self.query_key("count", conversation_id),
                                        lambda: self.ops.count_by_conversation(conversation_id))

    async def find_ids(self) -> set[int]:
        """Sem cache: serve para acertar o Qdrant com o banco."""
        return await self.ops.find_ids()

    async def find_by_ids(self, ids: list[int]) -> list[Chat]:
        return await self.ops.find_by_ids(ids)

    async def delete_by_id(self, id_: int) -> bool:
        return await self._mutate(lambda: self.ops.delete_by_id(id_))
