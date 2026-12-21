"""Busca de candidatos entre os currículos salvos."""

from __future__ import annotations

from fastapi import APIRouter, Response

import exceptions as ex
from service.candidate_search import Batch
from service.execution import VACANCY
from service.match import Existing, Progress

from .. import views as v
from ..depends import Actor, Container, parse_id
from ..views import iso
from ..stream import ndjson
from .resumes import attachment

router = APIRouter(prefix="/api/candidates")


def _event(event) -> dict:
    if isinstance(event, Existing):
        return {"type": "existing", "searchId": event.search_id}
    if isinstance(event, Progress):
        return {"type": "progress", "done": event.done, "total": event.total}
    if isinstance(event, Batch):
        return {"type": "results", "candidates": [v.candidate_view(h) for h in event.items], "done": event.done,
                "total": event.total}
    return {"type": "done", "unevaluated": event.unevaluated, "cached": event.cached}


@router.get("/search")
async def search(actor: Actor, c: Container, vacancyId: str | None = None, refresh: bool = False,
                 considerations: str | None = None):
    """Os currículos salvos que a IA aprovou para a vaga (precisa da permissão `resumes` na empresa dela). Responde em
    NDJSON: `progress`, `results` (os aprovados de cada lote) e, no fim, `done`.
    `considerations` é opcional: o que quem busca prefere nos currículos (a IA leva em conta)."""
    if vacancyId is None:
        raise ex.Invalid("Escolha a vaga.")
    vacancy_id = parse_id(vacancyId, "Vaga")
    await c.execution.wait(VACANCY, vacancy_id)
    prepared = await c.candidate_search.prepare(actor, vacancy_id, refresh, considerations)

    async def events():
        async for event in c.candidate_search.stream(actor, prepared):
            yield _event(event)

    return ndjson(events(), f"Busca de candidatos para {actor.email}")


@router.get("/searches")
async def searches(actor: Actor, c: Container):
    """As buscas salvas de quem está logado."""
    return [{"id": s.id, "source_id": vacancy.id, "title": vacancy.name, "company_id": vacancy.company_id,
             "count": count, "updated_at": iso(s.updated_at or s.created_at)}
            for s, vacancy, count in await c.candidate_search.saved_searches(actor)]


@router.delete("/searches/{id}", status_code=204)
async def delete_search(id: str, actor: Actor, c: Container):
    await c.candidate_search.delete_search(actor, parse_id(id, "Busca"))
    return Response(status_code=204)


@router.get("/searches/{id}")
async def saved_search(id: str, actor: Actor, c: Container):
    found = await c.candidate_search.saved_search(actor, parse_id(id, "Busca"))
    return {"candidates": [v.candidate_view(h) for h in found]}


@router.get("/{id}")
async def detail(id: str, actor: Actor, c: Container):
    d = await c.candidate_search.detail(actor, parse_id(id))
    return {"saved_resume_id": d.saved.id, "title": d.saved.title, "candidate_name": d.candidate_name,
            "file_name": d.saved.file_name, "content_type": d.saved.content_type, "content": d.content}


@router.get("/{id}/file")
async def file(id: str, actor: Actor, c: Container):
    """O arquivo para abrir no navegador (inline)."""
    return attachment(await c.candidate_search.file(actor, parse_id(id)), "inline")
