"""Busca de candidatos entre os currículos salvos."""

from __future__ import annotations

from fastapi import APIRouter

import exceptions as ex

from .. import views as v
from ..depends import Actor, Container, parse_id
from .resumes import attachment

router = APIRouter(prefix="/api/candidates")


@router.get("/search")
async def search(actor: Actor, c: Container, vacancyId: str | None = None):
    """Os currículos salvos que mais combinam com a vaga (precisa da permissão `resumes` na empresa dela)."""
    if vacancyId is None:
        raise ex.Invalid("Escolha a vaga.")
    return [v.candidate_view(h) for h in await c.candidate_search.search(actor, parse_id(vacancyId, "Vaga"))]


@router.get("/{id}")
async def detail(id: str, actor: Actor, c: Container):
    d = await c.candidate_search.detail(actor, parse_id(id))
    return {"saved_resume_id": d.saved.id, "title": d.saved.title, "candidate_name": d.candidate_name,
            "file_name": d.saved.file_name, "content_type": d.saved.content_type, "content": d.content}


@router.get("/{id}/file")
async def file(id: str, actor: Actor, c: Container):
    """O arquivo para abrir no navegador (inline)."""
    return attachment(await c.candidate_search.file(actor, parse_id(id)), "inline")
