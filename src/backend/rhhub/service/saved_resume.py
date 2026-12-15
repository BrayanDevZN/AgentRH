"""Currículos salvos: o candidato guarda seus arquivos com um nome e escolhe um deles ao se candidatar."""

from __future__ import annotations

from rhhub.domain import exceptions as ex
from rhhub.domain.models import ResumeFile, SavedResume, User
from rhhub.service.resume import MAX_BYTES, clean_name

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
    def __init__(self, saved, extractor, indexing=None):
        self.saved, self.extractor, self.indexing = saved, extractor, indexing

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
        created = await self.saved.create(
            SavedResume(None, actor.id, title, clean_name(file_name, type_.name.lower()), type_.content_type), content)
        if self.indexing is not None:  # entra na busca de candidatos, em segundo plano
            self.indexing.upsert(created.id)
        return created

    async def rename(self, actor: User, id_: int, title: str | None) -> SavedResume:
        await self._mine(actor, id_)
        return await self.saved.rename(id_, clean_title(title))

    async def file(self, actor: User, id_: int) -> ResumeFile:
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

    async def _mine(self, actor: User, id_: int) -> SavedResume:
        found = await self.saved.find_by_id(id_)
        if found is None or found.user_id != actor.id:  # o de outra pessoa não existe para você
            raise ex.NotFound("Currículo não encontrado.")
        return found
