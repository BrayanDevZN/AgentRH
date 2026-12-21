"""Candidaturas."""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, File, Form, Response, UploadFile
from pydantic import BaseModel

import exceptions as ex
from repository.database.models import ExecutionType, ResumeStatus
from service.execution import RESUME
from service.resume import MAX_BYTES

from .. import views as v
from ..depends import Actor, Container, parse_id, read_upload

router = APIRouter(prefix="/api/resumes")


class StageRequest(BaseModel):
    stage: str | None = None


def attachment(file: tuple[bytes, str, str], disposition: str = "attachment") -> Response:
    content, name, content_type = file
    return Response(content, media_type=content_type,
                    headers={"Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(name)}"})


@router.post("", status_code=201)
async def submit(actor: Actor, c: Container, vacancyId: str = Form(...), file: UploadFile | None = File(None),
                 savedResumeId: str | None = Form(None)):
    """multipart: vacancyId e file (PDF ou DOCX), ou savedResumeId (um currículo salvo). Responde 201 e já deixa a
    análise na fila."""
    data = await read_upload(file, MAX_BYTES, "O currículo pode ter no máximo 5 MB.") if file else None
    saved_id = parse_id(savedResumeId, "Currículo salvo") if savedResumeId else None
    vacancy_id = parse_id(vacancyId, "Vaga")
    async with c.execution.track(RESUME, ExecutionType.INSERT) as run:
        saved = await c.resume_service.submit(actor, vacancy_id, file.filename if file else None, data, saved_id)
        await run.target(saved.id)
    return v.resume_view(saved)


@router.get("/me")
async def mine(actor: Actor, c: Container):
    await c.execution.wait(RESUME)
    return [v.resume_view(r) for r in await c.resume_service.list_mine(actor)]


async def _with_names(c, resumes) -> list[dict]:
    """Para quem analisa: cada candidatura leva o nome do candidato (a lista de usuários é só do admin)."""
    names: dict[int, str | None] = {}
    views = []
    for r in resumes:
        if r.user_id not in names:
            found = await c.aside.user_aside.find_by_id(r.user_id)
            names[r.user_id] = found.name if found else None
        view = v.resume_view(r)
        if names[r.user_id]:
            view["candidate_name"] = names[r.user_id]
        views.append(view)
    return views


@router.get("")
async def all_resumes(actor: Actor, c: Container, status: str | None = None, vacancyId: str | None = None):
    """Admin do sistema vê tudo; quem tem a permissão `resumes` numa empresa vê só as vagas dela."""
    parsed = None
    if status and status.strip():
        try:
            parsed = ResumeStatus(status.strip().lower())
        except ValueError:
            raise ex.Invalid("Status inválido: use pending, aproved ou recuse.") from None
    vacancy = parse_id(vacancyId, "Vaga") if vacancyId is not None else None
    await c.execution.wait(RESUME)
    return await _with_names(c, await c.resume_service.list_all(actor, parsed, vacancy))


@router.get("/{id}")
async def get(id: str, actor: Actor, c: Container):
    resume_id = parse_id(id)
    await c.execution.wait(RESUME, resume_id)
    return v.resume_view(await c.resume_service.get(actor, resume_id))


@router.get("/{id}/file")
async def file(id: str, actor: Actor, c: Container):
    resume_id = parse_id(id)
    await c.execution.wait(RESUME, resume_id)
    return attachment(await c.resume_service.file(actor, resume_id))


@router.patch("/{id}/stage")
async def move_stage(id: str, body: StageRequest, actor: Actor, c: Container):
    """Quem tem `resumes` na empresa da vaga move o candidato aprovado e ele é avisado por e-mail."""
    resume_id = parse_id(id)
    async with c.execution.track(RESUME, ExecutionType.UPDATE, resume_id):
        moved = await c.stage_service.move(actor, resume_id, body.stage)
    return v.resume_view(moved)


@router.delete("/{id}", status_code=204)
async def delete(id: str, actor: Actor, c: Container):
    resume_id = parse_id(id)
    async with c.execution.track(RESUME, ExecutionType.DELETE, resume_id):
        await c.resume_service.delete(actor, resume_id)
    return Response(status_code=204)
