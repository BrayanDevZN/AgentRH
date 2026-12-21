"""Empresas, equipe e convites."""

from __future__ import annotations

from fastapi import APIRouter, File, Response, UploadFile
from pydantic import BaseModel

import exceptions as ex
from repository.database.models import ExecutionType
from service.execution import COMPANY
from service.photo import MAX_PHOTO_BYTES

from .. import views as v
from ..depends import Actor, Container, parse_id, parse_uuid, read_upload

router = APIRouter(prefix="/api")


class CompanyRequest(BaseModel):
    name: str | None = None
    cnpj: str | None = None
    niche: str | None = None
    description: str | None = None
    website: str | None = None
    location: str | None = None
    instagram: str | None = None


class InviteRequest(BaseModel):
    email: str | None = None
    permissions: list[str] | None = None


class PermissionsRequest(BaseModel):
    permissions: list[str] | None = None


async def _view(c, actor, company) -> dict:
    return v.company_view(await c.company_service.view(actor, company))


@router.get("/companies")
async def search(actor: Actor, c: Container, q: str | None = None, niche: str | None = None):
    """Pesquisa por nome, nicho, cidade ou CNPJ; `niche` filtra por um nicho exato."""
    await c.execution.wait(COMPANY)
    return [await _view(c, actor, company) for company in await c.company_service.search(q, niche)]


@router.get("/companies/niches")
async def niches(actor: Actor, c: Container):
    await c.execution.wait(COMPANY)
    return await c.company_service.niches()


@router.get("/companies/mine")
async def mine(actor: Actor, c: Container):
    await c.execution.wait(COMPANY)
    return [v.company_view(view) for view in await c.company_service.mine(actor)]


@router.post("/companies", status_code=201)
async def create(body: CompanyRequest, actor: Actor, c: Container):
    async with c.execution.track(COMPANY, ExecutionType.INSERT) as run:
        company = await c.company_service.create(actor, body.name, body.cnpj, body.niche, body.description,
                                                 body.website, body.location, body.instagram)
        await run.target(company.id)
    return await _view(c, actor, company)


@router.get("/companies/{id}")
async def get(id: str, actor: Actor, c: Container):
    company_id = parse_id(id)
    await c.execution.wait(COMPANY, company_id)
    return await _view(c, actor, await c.company_service.get(company_id))


@router.patch("/companies/{id}")
async def update(id: str, body: CompanyRequest, actor: Actor, c: Container):
    company_id = parse_id(id)
    async with c.execution.track(COMPANY, ExecutionType.UPDATE, company_id):
        company = await c.company_service.update(actor, company_id, body.name, body.cnpj, body.niche,
                                                 body.description, body.website, body.location, body.instagram)
    return await _view(c, actor, company)


@router.delete("/companies/{id}", status_code=204)
async def delete(id: str, actor: Actor, c: Container):
    company_id = parse_id(id)
    async with c.execution.track(COMPANY, ExecutionType.DELETE, company_id):
        await c.company_service.delete(actor, company_id)
    return Response(status_code=204)


@router.put("/companies/{id}/photo")
async def upload_photo(id: str, actor: Actor, c: Container, file: UploadFile = File(...)):
    data = await read_upload(file, MAX_PHOTO_BYTES, "A foto pode ter no máximo 2 MB.")
    company_id = parse_id(id)
    async with c.execution.track(COMPANY, ExecutionType.UPDATE, company_id):
        await c.company_service.upload_photo(actor, company_id, data)
    return {"status": True}


@router.get("/companies/{id}/photo")
async def photo(id: str, actor: Actor, c: Container):
    company_id = parse_id(id)
    await c.execution.wait(COMPANY, company_id)
    p = await c.company_service.photo(company_id)
    return Response(p.content, media_type=p.content_type, headers={"Cache-Control": "private, max-age=300"})


@router.delete("/companies/{id}/photo", status_code=204)
async def delete_photo(id: str, actor: Actor, c: Container):
    company_id = parse_id(id)
    async with c.execution.track(COMPANY, ExecutionType.UPDATE, company_id):
        await c.company_service.remove_photo(actor, company_id)
    return Response(status_code=204)


# ---- equipe ----
@router.get("/companies/{id}/members")
async def members(id: str, actor: Actor, c: Container):
    return [v.member_view(m) for m in await c.company_service.list_members(actor, parse_id(id))]


@router.patch("/companies/{id}/members/{user_id}/permissions")
async def set_permissions(id: str, user_id: str, body: PermissionsRequest, actor: Actor, c: Container):
    company_id, target = parse_id(id), parse_uuid(user_id)
    await c.company_service.set_permissions(actor, company_id, target, body.permissions)
    for m in await c.company_service.list_members(actor, company_id):
        if m.user.public_id == target:
            return v.member_view(m)
    raise ex.NotFound("Essa pessoa não é membro da empresa.")


@router.delete("/companies/{id}/members/{user_id}", status_code=204)
async def remove_member(id: str, user_id: str, actor: Actor, c: Container):
    await c.company_service.remove_member(actor, parse_id(id), parse_uuid(user_id))
    return Response(status_code=204)


# ---- convites ----
@router.get("/companies/{id}/invitations")
async def company_invitations(id: str, actor: Actor, c: Container):
    return [v.invitation_view(i) for i in await c.company_service.company_invitations(actor, parse_id(id))]


@router.post("/companies/{id}/invitations", status_code=201)
async def invite(id: str, body: InviteRequest, actor: Actor, c: Container):
    company_id = parse_id(id)
    created = await c.company_service.invite(actor, company_id, body.email, body.permissions)
    for view in await c.company_service.company_invitations(actor, company_id):
        if view.invitation.id == created.id:
            return v.invitation_view(view)
    raise ex.NotFound("Convite não encontrado.")


@router.delete("/companies/{id}/invitations/{invitation_id}", status_code=204)
async def cancel_invitation(id: str, invitation_id: str, actor: Actor, c: Container):
    await c.company_service.cancel_invitation(actor, parse_id(id), parse_id(invitation_id, "Convite"))
    return Response(status_code=204)


@router.get("/invitations/me")
async def my_invitations(actor: Actor, c: Container):
    return [v.invitation_view(i) for i in await c.company_service.my_invitations(actor)]


@router.post("/invitations/{id}/accept")
async def accept(id: str, actor: Actor, c: Container):
    company = await c.company_service.accept(actor, parse_id(id, "Convite"))
    return await _view(c, actor, company)


@router.post("/invitations/{id}/decline", status_code=204)
async def decline(id: str, actor: Actor, c: Container):
    await c.company_service.decline(actor, parse_id(id, "Convite"))
    return Response(status_code=204)
