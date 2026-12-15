from __future__ import annotations

from fastapi import APIRouter, File, Request, Response, UploadFile
from pydantic import BaseModel

from rhhub.application.web import support as s
from rhhub.domain.models import MAX_PHOTO_BYTES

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


def _svc(request: Request):
    return request.app.state.container.company_service


async def _view(request: Request, actor, company) -> dict:
    return s.company_view(await _svc(request).view(actor, company))


@router.get("/companies")
async def search(request: Request, q: str | None = None, niche: str | None = None):
    """Pesquisa por nome, nicho, cidade ou CNPJ; `niche` filtra por um nicho exato."""
    actor = await request.app.state.actor(request)
    return [await _view(request, actor, c) for c in await _svc(request).search(q, niche)]


@router.get("/companies/niches")
async def niches(request: Request):
    await request.app.state.actor(request)
    return await _svc(request).niches()


@router.get("/companies/mine")
async def mine(request: Request):
    actor = await request.app.state.actor(request)
    return [s.company_view(v) for v in await _svc(request).mine(actor)]


@router.post("/companies", status_code=201)
async def create(body: CompanyRequest, request: Request):
    actor = await request.app.state.actor(request)
    company = await _svc(request).create(actor, body.name, body.cnpj, body.niche, body.description, body.website,
                                         body.location, body.instagram)
    return await _view(request, actor, company)


@router.get("/companies/{id}")
async def get(id: str, request: Request):
    actor = await request.app.state.actor(request)
    return await _view(request, actor, await _svc(request).get(s.parse_id(id, "Id")))


@router.patch("/companies/{id}")
async def update(id: str, body: CompanyRequest, request: Request):
    actor = await request.app.state.actor(request)
    company = await _svc(request).update(actor, s.parse_id(id, "Id"), body.name, body.cnpj, body.niche,
                                         body.description, body.website, body.location, body.instagram)
    return await _view(request, actor, company)


@router.delete("/companies/{id}", status_code=204)
async def delete(id: str, request: Request):
    actor = await request.app.state.actor(request)
    await _svc(request).delete(actor, s.parse_id(id, "Id"))
    return Response(status_code=204)


@router.put("/companies/{id}/photo")
async def upload_photo(id: str, request: Request, file: UploadFile = File(...)):
    actor = await request.app.state.actor(request)
    data = await s.read_upload(file, MAX_PHOTO_BYTES, "A foto pode ter no máximo 2 MB.")
    await _svc(request).upload_photo(actor, s.parse_id(id, "Id"), data)
    return {"status": True}


@router.get("/companies/{id}/photo")
async def photo(id: str, request: Request):
    await request.app.state.actor(request)
    p = await _svc(request).photo(s.parse_id(id, "Id"))
    return Response(p.content, media_type=p.content_type, headers={"Cache-Control": "private, max-age=300"})


@router.delete("/companies/{id}/photo", status_code=204)
async def delete_photo(id: str, request: Request):
    actor = await request.app.state.actor(request)
    await _svc(request).remove_photo(actor, s.parse_id(id, "Id"))
    return Response(status_code=204)


# ---- equipe ----
@router.get("/companies/{id}/members")
async def members(id: str, request: Request):
    actor = await request.app.state.actor(request)
    return [s.member_view(m) for m in await _svc(request).list_members(actor, s.parse_id(id, "Id"))]


@router.patch("/companies/{id}/members/{user_id}/permissions")
async def set_permissions(id: str, user_id: str, body: PermissionsRequest, request: Request):
    actor = await request.app.state.actor(request)
    member = await _svc(request).set_permissions(actor, s.parse_id(id, "Id"), s.parse_uuid(user_id), body.permissions)
    return s.member_view(member)


@router.delete("/companies/{id}/members/{user_id}", status_code=204)
async def remove_member(id: str, user_id: str, request: Request):
    actor = await request.app.state.actor(request)
    await _svc(request).remove_member(actor, s.parse_id(id, "Id"), s.parse_uuid(user_id))
    return Response(status_code=204)


# ---- convites ----
@router.get("/companies/{id}/invitations")
async def company_invitations(id: str, request: Request):
    actor = await request.app.state.actor(request)
    return [s.invitation_view(i) for i in await _svc(request).company_invitations(actor, s.parse_id(id, "Id"))]


@router.post("/companies/{id}/invitations", status_code=201)
async def invite(id: str, body: InviteRequest, request: Request):
    actor = await request.app.state.actor(request)
    invitation = await _svc(request).invite(actor, s.parse_id(id, "Id"), body.email, body.permissions)
    return s.invitation_view(invitation)


@router.delete("/companies/{id}/invitations/{invitation_id}", status_code=204)
async def cancel_invitation(id: str, invitation_id: str, request: Request):
    actor = await request.app.state.actor(request)
    await _svc(request).cancel_invitation(actor, s.parse_id(id, "Id"), s.parse_id(invitation_id, "Convite"))
    return Response(status_code=204)


@router.get("/invitations/me")
async def my_invitations(request: Request):
    actor = await request.app.state.actor(request)
    return [s.invitation_view(i) for i in await _svc(request).my_invitations(actor)]


@router.post("/invitations/{id}/accept")
async def accept(id: str, request: Request):
    actor = await request.app.state.actor(request)
    company = await _svc(request).accept(actor, s.parse_id(id, "Convite"))
    return await _view(request, actor, company)


@router.post("/invitations/{id}/decline", status_code=204)
async def decline(id: str, request: Request):
    actor = await request.app.state.actor(request)
    await _svc(request).decline(actor, s.parse_id(id, "Convite"))
    return Response(status_code=204)
