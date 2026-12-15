from __future__ import annotations

from fastapi import APIRouter, File, Form, Request, UploadFile

from rhhub.application.web import support as s
from rhhub.service.resume import MAX_BYTES

router = APIRouter(prefix="/api/recommendations")


@router.post("")
async def recommend(request: Request, file: UploadFile | None = File(None), applyToAll: bool = Form(False),
                    savedResumeId: str | None = Form(None)):
    """multipart: file (PDF ou DOCX) ou savedResumeId (um currículo salvo), e applyToAll (opcional). Devolve as vagas abertas mais parecidas com o currículo,
    da mais para a menos parecida. Com applyToAll, o currículo já é enviado para todas elas (a análise vai para a fila).
    `status` de cada vaga: open (não enviado), sent (enviado agora), already (você já tinha se candidatado) ou
    failed (não foi possível; veja `error`)."""
    actor = await request.app.state.actor(request)
    c = request.app.state.container
    data = await s.read_upload(file, MAX_BYTES, "O currículo pode ter no máximo 5 MB.") if file else None
    saved_id = s.parse_id(savedResumeId, "Currículo salvo") if savedResumeId else None
    found = await c.recommendation_service.recommend(actor, file.filename if file else None, data, applyToAll,
                                                     saved_id)
    return {
        "sent": sum(1 for r in found if r.status == "sent"),
        "failed": sum(1 for r in found if r.status == "failed"),
        "vacancies": [{**s.vacancy_view(r.vacancy, False), "score": round(r.score, 4), "status": r.status,
                       **({"error": r.error} if r.error else {})} for r in found],
    }
