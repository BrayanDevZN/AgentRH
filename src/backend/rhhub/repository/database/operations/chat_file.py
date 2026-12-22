"""Tabela files."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import defer

from ..models import ChatFile
from .base import BaseOperations
from .logged import operation


class ChatFileOperations(BaseOperations):
    entity = "Arquivo da conversa"
    not_found_message = "Arquivo não encontrado"
    fk_message = "Conversa não encontrada"

    @operation()
    async def create(self, file: ChatFile) -> ChatFile:
        async with self.begin() as session:
            session.add(file)
            await session.flush()
        self.log.info("Arquivo criado: id=%s conversa=%s tipo=%s", file.id, file.conversation_id, file.type.value)
        return file

    @operation()
    async def find_by_id(self, id_: int) -> ChatFile | None:
        """Sem os bytes: é o que a tela e a tool de leitura usam."""
        async with self.begin() as session:
            query = select(ChatFile).options(defer(ChatFile.content)).where(ChatFile.id == id_)
            return (await session.execute(query)).scalar_one_or_none()

    @operation()
    async def find_content(self, id_: int) -> ChatFile | None:
        """Com os bytes (download e imagem para a IA)."""
        async with self.begin() as session:
            return await session.get(ChatFile, id_)

    @operation()
    async def find_by_conversation(self, conversation_id: int) -> list[ChatFile]:
        async with self.begin() as session:
            query = select(ChatFile).options(defer(ChatFile.content)) \
                .where(ChatFile.conversation_id == conversation_id).order_by(ChatFile.id)
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def find_by_chat(self, chat_id: int) -> list[ChatFile]:
        async with self.begin() as session:
            query = select(ChatFile).options(defer(ChatFile.content)).where(ChatFile.chat_id == chat_id) \
                .order_by(ChatFile.id)
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def attach(self, ids: list[int], conversation_id: int, chat_id: int) -> int:
        """Liga os arquivos da conversa à troca que acabou de ser gravada."""
        if not ids:
            return 0
        async with self.begin() as session:
            result = await session.execute(update(ChatFile).where(
                ChatFile.id.in_(ids), ChatFile.conversation_id == conversation_id, ChatFile.chat_id.is_(None))
                .values(chat_id=chat_id))
        self.log.info("%d arquivo(s) ligado(s) à troca %s", result.rowcount, chat_id)
        return result.rowcount

    @operation()
    async def delete_by_id(self, id_: int) -> bool:
        return await self._delete_by_id(ChatFile, id_)
