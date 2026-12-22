"""Currículos salvos: o candidato guarda seus arquivos com um nome e escolhe um deles ao se candidatar."""

from __future__ import annotations

import asyncio
import json

import exceptions as ex
from logs import log as _log
from repository.database.models import SavedResume, User
from utils.document import DocumentType
from utils.pdf_writer import build_pdf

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


def pages_json(pages: list[str]) -> str:
    """{"1": "texto da página 1", "2": ...}"""
    return json.dumps({str(n): page for n, page in enumerate(pages, 1)}, ensure_ascii=False)


class SavedResumeService:
    def __init__(self, saved_resume_aside, extractor, indexing=None):
        self.saved, self.extractor, self.indexing = saved_resume_aside, extractor, indexing

    async def list(self, actor: User) -> list[SavedResume]:
        return await self.saved.find_by_user(actor.id)

    async def create(self, actor: User, title: str | None, file_name: str | None,
                     content: bytes | None, pages: list[str] | None = None,
                     color: str | None = None) -> SavedResume:
        """`pages` e `color`: o que gerou o PDF, quando é o assistente. No envio, o texto é lido do arquivo."""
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
        source = pages_json(pages) if pages else await self._extracted(content, type_)
        created = await self.saved.create(SavedResume(
            user_id=actor.id, title=title, file=content, file_name=clean_name(file_name, type_.name.lower()),
            content_type=type_.content_type, pages=source, color=color or None))
        log.info("Currículo salvo %s criado por %s", created.id, actor.email)
        if self.indexing is not None:  # entra na busca de candidatos, em segundo plano
            self.indexing.upsert(created.id)
        return created

    async def get(self, actor: User, id_: int) -> SavedResume:
        return await self._mine(actor, id_)

    async def pages(self, actor: User, id_: int) -> tuple[dict[str, str], str | None]:
        """(páginas por número, cor). Currículo salvo antes de existir o JSON é lido do arquivo."""
        await self._mine(actor, id_)
        stored, color = await self.saved.find_source(id_) or (None, None)
        if not stored:
            content = (await self.file(actor, id_))[0]
            type_ = self.extractor.detect(content)
            stored = await self._extracted(content, type_) if type_ else None
        if not stored:
            log.warning("Currículo salvo %s sem texto legível", id_)
            raise ex.Unprocessable("Não foi possível ler esse currículo.")
        try:
            return json.loads(stored), color
        except ValueError as e:
            log.error("Páginas do currículo salvo %s ilegíveis: %r", id_, e)
            raise ex.Unprocessable("Não foi possível ler esse currículo.") from e

    async def _extracted(self, content: bytes, type_: DocumentType) -> str | None:
        """O JSON das páginas lidas do arquivo, ou None: um arquivo ilegível continua podendo ser guardado."""
        try:
            pages = await asyncio.to_thread(self.extractor.extract_pages, content, type_)
        except ex.AppException as e:
            log.warning("Currículo sem texto extraído: %s", e.message)
            return None
        return pages_json(pages) if any(pages) else None

    async def create_from_pages(self, actor: User, title: str | None, pages: list[str],
                                color: str | None = None) -> SavedResume:
        """Cria um PDF a partir das páginas, com as mesmas regras de um arquivo enviado."""
        title = clean_title(title)
        content = await asyncio.to_thread(build_pdf, pages, color)
        return await self.create(actor, title, f"{title}.pdf", content, pages, color)

    async def update_from_pages(self, actor: User, id_: int, pages: list[str],
                                color: str | None = None) -> SavedResume:
        """Troca o arquivo por um PDF feito das páginas. O nome do currículo continua."""
        found = await self._mine(actor, id_)
        content = await asyncio.to_thread(build_pdf, pages, color)
        if len(content) > MAX_BYTES:
            raise ex.Invalid("O currículo pode ter no máximo 5 MB.")
        updated = await self.saved.replace_file(id_, content, clean_name(f"{found.title}.pdf", "pdf"),
                                                DocumentType.PDF.content_type, pages_json(pages),
                                                color or None)
        log.info("Currículo salvo %s atualizado por %s", id_, actor.email)
        if self.indexing is not None:
            self.indexing.upsert(id_)
        return updated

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
