"""Currículos salvos: o candidato guarda seus arquivos com um nome e escolhe um deles ao se candidatar."""

from __future__ import annotations

import exceptions as ex
from logs import log as _log
from repository.database.models import SavedResume, User

from .resume import MAX_BYTES, clean_name

log = _log.getChild("service.saved_resume")

MAX_SAVED = 10
MAX_TITLE = 80


def clean_title(raw: str | None) -> str:
    title = " ".join((raw or "").split())
    if not title:
        raise ex.Invalid("Dê um nome ao currículo.")
    if len(title) > MAX_TITLE:
        raise ex.Invalid(f"O nome pode ter no máximo {MAX_TITLE} caracteres.")
    return title


class SavedResumeService:
    def __init__(self, saved_resume_aside, extractor, indexing=None):
        self.saved, self.extractor, self.indexing = saved_resume_aside, extractor, indexing

    async def list(self, actor: User) -> list[SavedResume]:
        return await self.saved.find_by_user(actor.id)

    async def create(self, actor: User, title: str | None, file_name: str | None,
                     content: bytes | None) -> SavedResume:
        title = clean_title(title)
        if not content:
            raise ex.Invalid("Envie o currículo.")
        if len(content) > MAX_BYTES:
            raise ex.Invalid("O currículo pode ter no máximo 5 MB.")
        type_ = self.extractor.detect(content)
        if type_ is None:
            raise ex.Invalid("O currículo precisa ser PDF ou DOCX.")
        if await self.saved.count_by_user(actor.id) >= MAX_SAVED:
            raise ex.Unprocessable(f"Você pode guardar até {MAX_SAVED} currículos. Exclua algum para salvar outro.")
        created = await self.saved.create(SavedResume(
            user_id=actor.id, title=title, file=content, file_name=clean_name(file_name, type_.name.lower()),
            content_type=type_.content_type))
        log.info("Currículo salvo %s criado por %s", created.id, actor.email)
        if self.indexing is not None:  # entra na busca de candidatos, em segundo plano
            self.indexing.upsert(created.id)
        return created

    async def rename(self, actor: User, id_: int, title: str | None) -> SavedResume:
        await self._mine(actor, id_)
        return await self.saved.rename(id_, clean_title(title))

    async def file(self, actor: User, id_: int) -> tuple[bytes, str, str]:
        """(conteúdo, nome do arquivo, content type)."""
        await self._mine(actor, id_)
        file = await self.saved.find_file(id_)
        if file is None:
            raise ex.NotFound("Currículo não encontrado.")
        return file

    async def delete(self, actor: User, id_: int) -> None:
        await self._mine(actor, id_)
        await self.saved.delete_by_id(id_)
        if self.indexing is not None:
            self.indexing.remove(id_)
        log.info("Currículo salvo %s excluído por %s", id_, actor.email)

    async def _mine(self, actor: User, id_: int) -> SavedResume:
        found = await self.saved.find_by_id(id_)
        if found is None or found.user_id != actor.id:  # o de outra pessoa não existe para você
            raise ex.NotFound("Currículo não encontrado.")
        return found
