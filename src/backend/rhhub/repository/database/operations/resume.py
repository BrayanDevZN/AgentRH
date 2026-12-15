"""Tabela resumes (candidaturas). As consultas de metadados não carregam a coluna `file`; só `find_file` lê o arquivo."""

from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import defer

import exceptions as ex

from ..models import Resume, ResumeStatus
from .base import BaseOperations
from .logged import operation

WITHOUT_FILE = defer(Resume.file)


class ResumeOperations(BaseOperations):
    entity = "Candidatura"
    not_found_message = "Candidatura não encontrada"
    fk_message = "Usuário ou vaga não encontrados"
    conflict_default = "Você já se candidatou a esta vaga"

    @operation()
    async def find_by_id(self, id_: int) -> Resume | None:
        async with self.begin() as session:
            query = select(Resume).options(WITHOUT_FILE).where(Resume.id == id_)
            return (await session.execute(query)).scalar_one_or_none()

    @operation()
    async def find_by_user_id(self, user_id: int) -> list[Resume]:
        async with self.begin() as session:
            query = select(Resume).options(WITHOUT_FILE).where(Resume.user_id == user_id) \
                .order_by(Resume.created_at.desc(), Resume.id.desc())
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def find_all(self, status: ResumeStatus | None = None, vacancy_id: int | None = None) -> list[Resume]:
        query = select(Resume).options(WITHOUT_FILE).order_by(Resume.created_at.desc(), Resume.id.desc())
        if status is not None:
            query = query.where(Resume.status == status)
        if vacancy_id is not None:
            query = query.where(Resume.vacancy_id == vacancy_id)
        async with self.begin() as session:
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def find_file(self, id_: int) -> tuple[bytes, str, str] | None:
        """(conteúdo, nome do arquivo, content type) ou None."""
        async with self.begin() as session:
            query = select(Resume.file, Resume.file_name, Resume.content_type).where(Resume.id == id_)
            row = (await session.execute(query)).first()
        return None if row is None else (row.file, row.file_name, row.content_type)

    @operation()
    async def exists_by_user_id_and_vacancy_id(self, user_id: int, vacancy_id: int) -> bool:
        async with self.begin() as session:
            query = select(Resume.id).where(Resume.user_id == user_id, Resume.vacancy_id == vacancy_id).limit(1)
            return (await session.execute(query)).first() is not None

    @operation()
    async def create(self, resume: Resume) -> Resume:
        """Grava a candidatura com o arquivo (`resume.file`)."""
        if not resume.file:
            self.log.warning("Candidatura sem arquivo recusada (usuário=%s vaga=%s)", resume.user_id,
                             resume.vacancy_id)
            raise ex.Invalid("O arquivo do currículo está vazio")
        async with self.begin() as session:
            session.add(resume)
            await session.flush()
        self.log.info("Candidatura criada: id=%s usuário=%s vaga=%s", resume.id, resume.user_id, resume.vacancy_id)
        return resume

    @operation()
    async def update_result(self, id_: int, status: ResumeStatus, reason: str | None) -> Resume:
        await self._update(id_, status=status, reason=reason)
        self.log.info("Resultado da candidatura %s: %s", id_, status.value)
        return await self._reload(id_)

    @operation()
    async def update_stage(self, id_: int, stage: str) -> Resume:
        await self._update(id_, stage=stage)
        self.log.info("Candidatura %s movida para a etapa %s", id_, stage)
        return await self._reload(id_)

    @operation()
    async def delete_by_id(self, id_: int) -> bool:
        return await self._delete_by_id(Resume, id_)

    async def _update(self, id_: int, **values) -> None:
        async with self.begin() as session:
            result = await session.execute(update(Resume).where(Resume.id == id_).values(**values))
        if result.rowcount == 0:
            self.log.warning("Candidatura %s não existe: nada a atualizar", id_)
            raise ex.NotFound(self.not_found_message)

    async def _reload(self, id_: int) -> Resume:
        resume = await self.find_by_id(id_)
        if resume is None:
            raise ex.NotFound(self.not_found_message)
        return resume
