"""Tabela files."""

from __future__ import annotations

from ..database.models import ChatFile
from .base import SHORT, BaseAside


class ChatFileAside(BaseAside):
    table = "chat_file"
    model = ChatFile
    ttl = SHORT
    exclude = ("content",)  # os bytes nunca vão para o cache

    async def create(self, file: ChatFile) -> ChatFile:
        return await self._create(lambda: self.ops.create(file))

    async def find_by_id(self, id_: int) -> ChatFile | None:
        return await self._cached_one(self.id_key(id_), lambda: self.ops.find_by_id(id_))

    async def find_content(self, id_: int) -> ChatFile | None:
        """Com os bytes, direto do banco."""
        return await self.ops.find_content(id_)

    async def find_by_conversation(self, conversation_id: int) -> list[ChatFile]:
        return await self._cached_list(self.query_key("conversation", conversation_id),
                                       lambda: self.ops.find_by_conversation(conversation_id))

    async def find_by_chat(self, chat_id: int) -> list[ChatFile]:
        return await self._cached_list(self.query_key("chat", chat_id), lambda: self.ops.find_by_chat(chat_id))

    async def attach(self, ids: list[int], conversation_id: int, chat_id: int) -> int:
        return await self._mutate(lambda: self.ops.attach(ids, conversation_id, chat_id))

    async def delete_by_id(self, id_: int) -> bool:
        return await self._mutate(lambda: self.ops.delete_by_id(id_))
