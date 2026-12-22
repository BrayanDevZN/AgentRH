"""Tabela conversation."""

from __future__ import annotations

from ..database.models import Conversation
from .base import SHORT, BaseAside


class ConversationAside(BaseAside):
    table = "conversation"
    model = Conversation
    ttl = SHORT
    cascade = ("cache:chat:", "cache:chat_file:")  # apagar a conversa leva as trocas dela

    async def create(self, conversation: Conversation) -> Conversation:
        return await self._create(lambda: self.ops.create(conversation))

    async def find_by_id(self, id_: int) -> Conversation | None:
        return await self._cached_one(self.id_key(id_), lambda: self.ops.find_by_id(id_))

    async def find_by_user(self, user_id: int) -> list[Conversation]:
        return await self._cached_list(self.query_key("user", user_id), lambda: self.ops.find_by_user(user_id))

    async def rename(self, id_: int, name: str) -> None:
        return await self._mutate(lambda: self.ops.rename(id_, name))

    async def delete_by_id(self, id_: int) -> bool:
        return await self._mutate(lambda: self.ops.delete_by_id(id_), also=self.cascade)
