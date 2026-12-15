"""Recomendação de vagas a partir de um currículo."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, UploadFile

from service.resume import MAX_BYTES

from .. import views as v
from ..depends import Actor, Container, parse_id, read_upload

router = APIRouter(prefix="/api/recommendations")


@router.post("")
async def recommend(actor: Actor, c: Container, file: UploadFile | None = File(None), applyToAll: bool = Form(False),
                    savedResumeId: str | None = Form(None)):
    """multipart: file (PDF ou DOCX) ou savedResumeId, e applyToAll (opcional). Devolve as vagas abertas mais parecidas,
    da mais para a menos parecida. `status` de cada vaga: open, sent, already ou failed (veja `error`)."""
    data = await read_upload(file, MAX_BYTES, "O currículo pode ter no máximo 5 MB.") if file else None
    saved_id = parse_id(savedResumeId, "Currículo salvo") if savedResumeId else None
    found = await c.recommendation_service.recommend(actor, file.filename if file else None, data, applyToAll,
                                                     saved_id)
    vacancies = []
    for r in found:
        vacancies.append({**v.vacancy_view(await c.vacancy_service.view(r.vacancy), False),
                          "score": round(r.score, 4), "status": r.status,
                          **({"error": r.error} if r.error else {})})
    return {"sent": sum(1 for r in found if r.status == "sent"),
            "failed": sum(1 for r in found if r.status == "failed"), "vacancies": vacancies}
