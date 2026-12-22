"""Tabela saved_resumes. As consultas de metadados não carregam a coluna `file`; só `find_file` lê o arquivo."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import defer

import exceptions as ex

from ..models import SavedResume
from .base import BaseOperations
from .logged import operation

WITHOUT_FILE = (defer(SavedResume.file), defer(SavedResume.pages))  # o conteúdo não vai nas consultas


class SavedResumeOperations(BaseOperations):
    entity = "Currículo salvo"
    not_found_message = "Currículo não encontrado."
    fk_message = "Usuário não encontrado"
    conflict_default = "Você já tem um currículo com esse nome."

    @operation()
    async def find_by_user(self, user_id: int) -> list[SavedResume]:
        async with self.begin() as session:
            query = select(SavedResume).options(*WITHOUT_FILE).where(SavedResume.user_id == user_id) \
                .order_by(SavedResume.created_at.desc(), SavedResume.id.desc())
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def find_by_id(self, id_: int) -> SavedResume | None:
        async with self.begin() as session:
            query = select(SavedResume).options(*WITHOUT_FILE).where(SavedResume.id == id_)
            return (await session.execute(query)).scalar_one_or_none()

    @operation()
    async def find_file(self, id_: int) -> tuple[bytes, str, str] | None:
        """(conteúdo, nome do arquivo, content type) ou None."""
        async with self.begin() as session:
            query = select(SavedResume.file, SavedResume.file_name, SavedResume.content_type) \
                .where(SavedResume.id == id_)
            row = (await session.execute(query)).first()
        return None if row is None else (row.file, row.file_name, row.content_type)

    @operation()
    async def find_source(self, id_: int) -> tuple[str | None, str | None] | None:
        """(JSON das páginas, cor) ou None."""
        async with self.begin() as session:
            query = select(SavedResume.pages, SavedResume.color).where(SavedResume.id == id_)
            row = (await session.execute(query)).first()
        return None if row is None else (row.pages, row.color)

    @operation()
    async def find_by_ids(self, ids: list[int]) -> list[SavedResume]:
        if not ids:
            return []
        async with self.begin() as session:
            query = select(SavedResume).options(*WITHOUT_FILE).where(SavedResume.id.in_(ids))
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def all_ids(self) -> set[int]:
        async with self.begin() as session:
            return set((await session.execute(select(SavedResume.id))).scalars().all())

    @operation()
    async def count_by_user(self, user_id: int) -> int:
        async with self.begin() as session:
            query = select(func.count()).select_from(SavedResume).where(SavedResume.user_id == user_id)
            return (await session.execute(query)).scalar_one()

    @operation()
    async def create(self, saved: SavedResume) -> SavedResume:
        """Grava o currículo com o arquivo (`saved.file`)."""
        if not saved.file:
            self.log.warning("Currículo salvo sem arquivo recusado (usuário=%s)", saved.user_id)
            raise ex.Invalid("O arquivo do currículo está vazio")
        async with self.begin() as session:
            session.add(saved)
            await session.flush()
        self.log.info("Currículo salvo criado: id=%s usuário=%s", saved.id, saved.user_id)
        return saved

    @operation()
    async def rename(self, id_: int, title: str) -> SavedResume:
        async with self.begin() as session:
            saved = (await session.execute(
                select(SavedResume).options(*WITHOUT_FILE).where(SavedResume.id == id_))).scalar_one_or_none()
            if saved is None:
                self.log.warning("Renomear currículo inexistente: id=%s", id_)
                raise ex.NotFound(self.not_found_message)
            saved.title = title
        self.log.info("Currículo %s renomeado para %r", id_, title)
        return saved

    @operation()
    async def replace_file(self, id_: int, content: bytes, file_name: str, content_type: str,
                           pages: str | None = None, color: str | None = None) -> SavedResume:
        if not content:
            self.log.warning("Troca de arquivo vazio recusada: id=%s", id_)
            raise ex.Invalid("O arquivo do currículo está vazio")
        async with self.begin() as session:
            saved = (await session.execute(
                select(SavedResume).options(*WITHOUT_FILE).where(SavedResume.id == id_))).scalar_one_or_none()
            if saved is None:
                self.log.warning("Trocar o arquivo de currículo inexistente: id=%s", id_)
                raise ex.NotFound(self.not_found_message)
            saved.file, saved.file_name, saved.content_type = content, file_name, content_type
            saved.pages, saved.color = pages, color
        self.log.info("Arquivo do currículo %s trocado (%d bytes)", id_, len(content))
        return saved

    @operation()
    async def delete_by_id(self, id_: int) -> bool:
        return await self._delete_by_id(SavedResume, id_)
