"""Recomendação de vagas a partir de um currículo salvo, respondida em stream."""

from __future__ import annotations

from fastapi import APIRouter, Response, Form

from service import rules
from service.execution import VACANCY
from service.match import Existing, Progress
from service.recommendation import Batch, clean_filters

from .. import views as v
from ..depends import Actor, Container, parse_id
from ..views import iso
from ..stream import ndjson

router = APIRouter(prefix="/api/recommendations")


async def _vacancy(c, r) -> dict:
    return {**v.vacancy_view(await c.vacancy_service.view(r.vacancy), False), "score": round(r.score, 4),
            "status": r.status, **({"error": r.error} if r.error else {})}


async def _event(c, event) -> dict:
    if isinstance(event, Existing):
        return {"type": "existing", "searchId": event.search_id}
    if isinstance(event, Progress):
        return {"type": "progress", "done": event.done, "total": event.total}
    if isinstance(event, Batch):
        vacancies = [await _vacancy(c, r) for r in event.items]
        return {"type": "results", "vacancies": vacancies, "done": event.done, "total": event.total}
    return {"type": "done", "sent": event.sent, "failed": event.failed, "unevaluated": event.unevaluated,
            "cached": event.cached}


@router.post("")
async def recommend(actor: Actor, c: Container, savedResumeId: str | None = Form(None),
                    applyToAll: bool = Form(False), refresh: bool = Form(False), niche: str | None = Form(None),
                    workModel: str | None = Form(None), state: str | None = Form(None),
                    city: str | None = Form(None), neighborhood: str | None = Form(None),
                    street: str | None = Form(None), zipCode: str | None = Form(None),
                    preferences: str | None = Form(None)):
    """multipart: savedResumeId e applyToAll (opcional). Responde em NDJSON (um JSON por linha): `progress`, `results`
    (as vagas aprovadas pela IA em cada lote; `status`: open, sent, already ou failed), e no fim `done`. Depois que o
    stream começa o status HTTP não muda mais: uma falha chega como `error`."""
    saved_id = parse_id(savedResumeId, "Currículo salvo") if savedResumeId else None
    await c.execution.wait(VACANCY)
    filters = await clean_filters(c.cities, niche, workModel, state, city, neighborhood, street, zipCode)
    search = await c.recommendation_service.prepare(actor, saved_id, refresh, filters,
                                                    rules.candidate_preferences(preferences))

    async def events():
        async for event in c.recommendation_service.stream(actor, search, applyToAll):
            yield await _event(c, event)

    return ndjson(events(), f"Recomendação para {actor.email}")


@router.get("/searches")
async def searches(actor: Actor, c: Container):
    """As buscas salvas de quem está logado."""
    return [{"id": s.id, "source_id": resume.id, "title": resume.title, "count": count,
             "updated_at": iso(s.updated_at or s.created_at)}
            for s, resume, count in await c.recommendation_service.saved_searches(actor)]


@router.delete("/searches/{id}", status_code=204)
async def delete_search(id: str, actor: Actor, c: Container):
    await c.recommendation_service.delete_search(actor, parse_id(id, "Busca"))
    return Response(status_code=204)


@router.get("/searches/{id}")
async def saved_search(id: str, actor: Actor, c: Container):
    await c.execution.wait(VACANCY)
    found = await c.recommendation_service.saved_search(actor, parse_id(id, "Busca"))
    return {"vacancies": [await _vacancy(c, r) for r in found]}
