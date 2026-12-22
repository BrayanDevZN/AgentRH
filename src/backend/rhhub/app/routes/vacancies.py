"""Vagas e fotos das vagas."""

from __future__ import annotations

from fastapi import APIRouter, File, Response, UploadFile
from pydantic import BaseModel

from repository.database.models import ExecutionType
from service.execution import VACANCY
from service.permissions import CompanyPermission
from service.photo import MAX_PHOTO_BYTES

from .. import views as v
from ..depends import Actor, Container, parse_id, read_upload

router = APIRouter(prefix="/api/vacancies")


class LocationRequest(BaseModel):
    """Estado e cidade são conferidos no IBGE; o resto é opcional."""

    state: str | None = None
    city: str | None = None
    neighborhood: str | None = None
    street: str | None = None
    number: str | None = None
    zipCode: str | None = None
    complement: str | None = None


class VacancyRequest(BaseModel):
    companyId: int | None = None
    name: str | None = None
    description: str | None = None
    requirements: str | None = None
    responsibilities: str | None = None
    preferences: str | None = None  # interna: só quem gerencia a vaga vê
    niche: str | None = None  # vazio: vale o nicho da empresa
    workModel: str | None = None  # presencial, hibrido ou remoto
    location: LocationRequest | None = None  # obrigatório (estado e cidade) quando não é remota
    stages: list[str] | None = None
    expiresAt: str | None = None


def _place(body: VacancyRequest) -> dict | None:
    return body.location.model_dump() if body.location else None


async def _manages(c, actor, vacancy) -> bool:
    """created_by e applicants só para quem gerencia a vaga: admin do sistema ou quem tem `vacancies` na empresa."""
    if actor.is_admin:
        return True
    return await c.access.can(actor, vacancy.company_id, CompanyPermission.VACANCIES)


@router.get("")
async def list_vacancies(actor: Actor, c: Container, companyId: str | None = None):
    company = parse_id(companyId, "Empresa") if companyId is not None else None
    await c.execution.wait(VACANCY)
    return [v.vacancy_view(view, await _manages(c, actor, view.vacancy)) for view in
            await c.vacancy_service.list(company)]


@router.get("/{id}")
async def get_vacancy(id: str, actor: Actor, c: Container):
    vacancy_id = parse_id(id)
    await c.execution.wait(VACANCY, vacancy_id)
    view = await c.vacancy_service.get(vacancy_id)
    return v.vacancy_view(view, await _manages(c, actor, view.vacancy))


@router.post("", status_code=201)
async def create(body: VacancyRequest, actor: Actor, c: Container):
    async with c.execution.track(VACANCY, ExecutionType.INSERT) as run:
        created = await c.vacancy_service.create(actor, body.companyId, body.name, body.description,
                                                 body.requirements, body.responsibilities, body.stages, body.expiresAt,
                                                 body.preferences, body.niche, body.workModel, _place(body))
        await run.target(created.id)
    return v.vacancy_view(await c.vacancy_service.view(created), True)


@router.patch("/{id}")
async def update(id: str, body: VacancyRequest, actor: Actor, c: Container):
    vacancy_id = parse_id(id)
    async with c.execution.track(VACANCY, ExecutionType.UPDATE, vacancy_id):
        saved = await c.vacancy_service.update(actor, vacancy_id, body.name, body.description, body.requirements,
                                               body.responsibilities, body.stages, body.expiresAt, body.preferences, body.niche,
                                               body.workModel, _place(body))
    return v.vacancy_view(await c.vacancy_service.view(saved), True)


@router.put("/{id}/photo")
async def upload_photo(id: str, actor: Actor, c: Container, file: UploadFile = File(...)):
    """multipart: file (JPEG, PNG ou WebP, até 2 MB). Exige a permissão `vacancies` na empresa da vaga."""
    data = await read_upload(file, MAX_PHOTO_BYTES, "A foto pode ter no máximo 2 MB.")
    vacancy_id = parse_id(id)
    async with c.execution.track(VACANCY, ExecutionType.UPDATE, vacancy_id):
        await c.vacancy_service.upload_photo(actor, vacancy_id, data)
    return {"status": True}


@router.get("/{id}/photo")
async def photo(id: str, actor: Actor, c: Container):
    vacancy_id = parse_id(id)
    await c.execution.wait(VACANCY, vacancy_id)
    p = await c.vacancy_service.photo(vacancy_id)
    # muda pouco e a lista pede uma por vaga: 5 min em cache; quem troca a foto força com ?v=
    return Response(p.content, media_type=p.content_type, headers={"Cache-Control": "private, max-age=300"})


@router.delete("/{id}/photo", status_code=204)
async def delete_photo(id: str, actor: Actor, c: Container):
    vacancy_id = parse_id(id)
    async with c.execution.track(VACANCY, ExecutionType.UPDATE, vacancy_id):
        await c.vacancy_service.remove_photo(actor, vacancy_id)
    return Response(status_code=204)


@router.delete("/{id}", status_code=204)
async def delete(id: str, actor: Actor, c: Container):
    vacancy_id = parse_id(id)
    async with c.execution.track(VACANCY, ExecutionType.DELETE, vacancy_id):
        await c.vacancy_service.delete(actor, vacancy_id)
    return Response(status_code=204)
