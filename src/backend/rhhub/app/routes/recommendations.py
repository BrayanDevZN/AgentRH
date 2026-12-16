"""Recomendação de vagas a partir de um currículo salvo, respondida em stream."""

from __future__ import annotations

from fastapi import APIRouter, Form

from service.match import Progress
from service.recommendation import Batch

from .. import views as v
from ..depends import Actor, Container, parse_id
from ..stream import ndjson

router = APIRouter(prefix="/api/recommendations")


async def _event(c, event) -> dict:
    if isinstance(event, Progress):
        return {"type": "progress", "done": event.done, "total": event.total}
    if isinstance(event, Batch):
        vacancies = []
        for r in event.items:
            vacancies.append({**v.vacancy_view(await c.vacancy_service.view(r.vacancy), False),
                              "score": round(r.score, 4), "status": r.status,
                              **({"error": r.error} if r.error else {})})
        return {"type": "results", "vacancies": vacancies, "done": event.done, "total": event.total}
    return {"type": "done", "sent": event.sent, "failed": event.failed, "unevaluated": event.unevaluated,
            "cached": event.cached}


@router.post("")
async def recommend(actor: Actor, c: Container, savedResumeId: str | None = Form(None),
                    applyToAll: bool = Form(False)):
    """multipart: savedResumeId e applyToAll (opcional). Responde em NDJSON (um JSON por linha): `progress`, `results`
    (as vagas aprovadas pela IA em cada lote; `status`: open, sent, already ou failed), e no fim `done`. Depois que o
    stream começa o status HTTP não muda mais: uma falha chega como `error`."""
    saved_id = parse_id(savedResumeId, "Currículo salvo") if savedResumeId else None
    search = await c.recommendation_service.prepare(actor, saved_id)

    async def events():
        async for event in c.recommendation_service.stream(actor, search, applyToAll):
            yield await _event(c, event)

    return ndjson(events(), f"Recomendação para {actor.email}")
