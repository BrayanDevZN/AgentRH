from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from pydantic import BaseModel

from rhhub.application.web import support as s
from rhhub.domain import exceptions as ex
from rhhub.domain.models import ResumeStatus
from rhhub.service.resume import MAX_BYTES

router = APIRouter(prefix="/api/resumes")


class StageRequest(BaseModel):
    stage: str | None = None


def _c(request: Request):
    return request.app.state.container


@router.post("", status_code=201)
async def submit(request: Request, vacancyId: str = Form(...), file: UploadFile | None = File(None),
                 savedResumeId: str | None = Form(None)):
    """multipart: vacancyId e file (PDF ou DOCX), ou savedResumeId (um currículo salvo). Responde 201 e já deixa a
    análise na fila."""
    actor = await request.app.state.actor(request)
    data = await s.read_upload(file, MAX_BYTES, "O currículo pode ter no máximo 5 MB.") if file else None
    saved_id = s.parse_id(savedResumeId, "Currículo salvo") if savedResumeId else None
    saved = await _c(request).resume_service.submit(actor, s.parse_id(vacancyId, "Vaga"),
                                                    file.filename if file else None, data, saved_id)
    return s.resume_view(saved)


@router.get("/me")
async def mine(request: Request):
    actor = await request.app.state.actor(request)
    return [s.resume_view(r) for r in await _c(request).resume_service.list_mine(actor)]


async def _with_names(request: Request, resumes) -> list[dict]:
    """Para quem analisa: cada candidatura leva o nome do candidato (a lista de usuários é só do admin)."""
    users, names = _c(request).users, {}
    views = []
    for r in resumes:
        if r.user_id not in names:
            found = await users.find_by_id(r.user_id)
            names[r.user_id] = found.name if found else None
        view = s.resume_view(r)
        if names[r.user_id]:
            view["candidate_name"] = names[r.user_id]
        views.append(view)
    return views


@router.get("")
async def all_resumes(request: Request, status: str | None = None, vacancyId: str | None = None):
    """Admin do sistema vê tudo; quem tem a permissão `resumes` numa empresa vê só as vagas dela. Filtros: status e vacancyId."""
    actor = await request.app.state.actor(request)
    parsed = None
    if status and status.strip():
        try:
            parsed = ResumeStatus.parse(status)
        except ValueError:
            raise ex.Invalid("Status inválido: use pending, aproved ou recuse.") from None
    vacancy = s.parse_id(vacancyId, "Vaga") if vacancyId is not None else None
    return await _with_names(request, await _c(request).resume_service.list_all(actor, parsed, vacancy))


@router.get("/{id}")
async def get(id: str, request: Request):
    actor = await request.app.state.actor(request)
    return s.resume_view(await _c(request).resume_service.get(actor, s.parse_id(id, "Id")))


@router.get("/{id}/file")
async def file(id: str, request: Request):
    actor = await request.app.state.actor(request)
    f = await _c(request).resume_service.file(actor, s.parse_id(id, "Id"))
    return Response(f.content, media_type=f.content_type, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.file_name)}"})


@router.patch("/{id}/stage")
async def move_stage(id: str, body: StageRequest, request: Request):
    """Só admin: move o candidato aprovado para outra etapa da vaga e avisa o candidato por e-mail."""
    actor = await request.app.state.actor(request)
    return s.resume_view(await _c(request).stage_service.move(actor, s.parse_id(id, "Id"), body.stage))


@router.delete("/{id}", status_code=204)
async def delete(id: str, request: Request):
    actor = await request.app.state.actor(request)
    await _c(request).resume_service.delete(actor, s.parse_id(id, "Id"))
    return Response(status_code=204)
