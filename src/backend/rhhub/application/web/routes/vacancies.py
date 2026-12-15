from __future__ import annotations

from fastapi import APIRouter, File, Request, Response, UploadFile
from pydantic import BaseModel

from rhhub.application.web import support as s
from rhhub.domain.models import MAX_PHOTO_BYTES

router = APIRouter(prefix="/api/vacancies")


class VacancyRequest(BaseModel):
    name: str | None = None
    description: str | None = None
    requirements: str | None = None
    responsibilities: str | None = None
    stages: list[str] | None = None
    expiresAt: str | None = None


def _svc(request: Request):
    return request.app.state.container.vacancy_service


@router.get("")
async def list_vacancies(request: Request):
    actor = await request.app.state.actor(request)
    return [s.vacancy_view(v, actor.is_admin) for v in await _svc(request).list()]


@router.get("/{id}")
async def get_vacancy(id: str, request: Request):
    actor = await request.app.state.actor(request)
    return s.vacancy_view(await _svc(request).get(s.parse_id(id, "Id")), actor.is_admin)


@router.post("", status_code=201)
async def create(body: VacancyRequest, request: Request):
    actor = await request.app.state.actor(request)
    v = await _svc(request).create(actor, body.name, body.description, body.requirements, body.responsibilities,
                                   body.stages, body.expiresAt)
    return s.vacancy_view(v, True)


@router.patch("/{id}")
async def update(id: str, body: VacancyRequest, request: Request):
    actor = await request.app.state.actor(request)
    v = await _svc(request).update(actor, s.parse_id(id, "Id"), body.name, body.description, body.requirements,
                                   body.responsibilities, body.stages, body.expiresAt)
    return s.vacancy_view(v, True)


@router.put("/{id}/photo")
async def upload_photo(id: str, request: Request, file: UploadFile = File(...)):
    """multipart: file (JPEG, PNG ou WebP, até 2 MB). Só admin."""
    actor = await request.app.state.actor(request)
    data = await s.read_upload(file, MAX_PHOTO_BYTES, "A foto pode ter no máximo 2 MB.")
    await _svc(request).upload_photo(actor, s.parse_id(id, "Id"), data)
    return {"status": True}


@router.get("/{id}/photo")
async def photo(id: str, request: Request):
    await request.app.state.actor(request)
    p = await _svc(request).photo(s.parse_id(id, "Id"))
    # muda pouco e a lista pede uma por vaga: 5 min em cache; quem troca a foto força com ?v=
    return Response(p.content, media_type=p.content_type, headers={"Cache-Control": "private, max-age=300"})


@router.delete("/{id}/photo", status_code=204)
async def delete_photo(id: str, request: Request):
    actor = await request.app.state.actor(request)
    await _svc(request).remove_photo(actor, s.parse_id(id, "Id"))
    return Response(status_code=204)


@router.delete("/{id}", status_code=204)
async def delete(id: str, request: Request):
    actor = await request.app.state.actor(request)
    await _svc(request).delete(actor, s.parse_id(id, "Id"))
    return Response(status_code=204)
