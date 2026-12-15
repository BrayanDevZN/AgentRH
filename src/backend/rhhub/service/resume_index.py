"""Mantém os currículos salvos no Qdrant (a collection da busca de candidatos). Quem salva ou apaga o currículo só
avisa (`VacancyIndexing`, em segundo plano, pelo Kafka); o consumer faz o trabalho aqui, sem travar a API."""

from __future__ import annotations

import asyncio
import logging

from rhhub.service.recommendation import chunks

log = logging.getLogger(__name__)
MAX_CONTENT_CHARS = 20_000


class ResumeIndexingService:
    def __init__(self, saved, extractor, store):
        self.saved, self.extractor, self.store = saved, extractor, store

    async def execute(self, action: str, saved_resume_id: int) -> None:
        if action == "delete":
            await self.store.delete(saved_resume_id)
            return
        saved = await self.saved.find_by_id(saved_resume_id)
        file = await self.saved.find_file(saved_resume_id) if saved else None
        if saved is None or file is None:  # apagado antes do aviso chegar
            await self.store.delete(saved_resume_id)
            return
        text = await asyncio.to_thread(self._text, file.content)
        if not text:
            log.warning("Currículo salvo %s sem texto legível: fora da busca", saved_resume_id)
            await self.store.delete(saved_resume_id)
            return
        await self.store.upsert(saved.id, saved.user_id, text[:MAX_CONTENT_CHARS], chunks(text))

    def _text(self, content: bytes) -> str:
        type_ = self.extractor.detect(content)
        if type_ is None:
            return ""
        try:
            return self.extractor.extract(content, type_).strip()
        except Exception as e:  # noqa: BLE001 - arquivo ilegível não derruba o job
            log.warning("Currículo salvo ilegível: %r", e)
            return ""

    async def reconcile(self) -> tuple[int, int]:
        """Indexa os currículos que faltam e tira do Qdrant os que não existem mais. Devolve (adicionados, removidos)."""
        existing, indexed = await self.saved.all_ids(), await self.store.ids()
        for saved_id in sorted(existing - indexed):
            await self.execute("upsert", saved_id)
        for saved_id in sorted(indexed - existing):
            await self.store.delete(saved_id)
        return len(existing - indexed), len(indexed - existing)
