from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Request, Response

from rhhub.application.web import support as s
from rhhub.domain import exceptions as ex

router = APIRouter(prefix="/api/candidates")


def _c(request: Request):
    return request.app.state.container


@router.get("/search")
async def search(request: Request, vacancyId: str | None = None):
    """Os currículos salvos que mais combinam com a vaga (precisa da permissão `resumes` na empresa dela)."""
    actor = await request.app.state.actor(request)
    if vacancyId is None:
        raise ex.Invalid("Escolha a vaga.")
    hits = await _c(request).candidate_search.search(actor, s.parse_id(vacancyId, "Vaga"))
    return [s.candidate_view(h) for h in hits]


@router.get("/{id}")
async def detail(id: str, request: Request):
    actor = await request.app.state.actor(request)
    d = await _c(request).candidate_search.detail(actor, s.parse_id(id, "Id"))
    return {"saved_resume_id": d.saved.id, "title": d.saved.title, "candidate_name": d.candidate_name,
            "file_name": d.saved.file_name, "content_type": d.saved.content_type, "content": d.content}


@router.get("/{id}/file")
async def file(id: str, request: Request):
    """O arquivo para abrir no navegador (inline)."""
    actor = await request.app.state.actor(request)
    f = await _c(request).candidate_search.file(actor, s.parse_id(id, "Id"))
    return Response(f.content, media_type=f.content_type, headers={
        "Content-Disposition": f"inline; filename*=UTF-8''{quote(f.file_name)}"})
