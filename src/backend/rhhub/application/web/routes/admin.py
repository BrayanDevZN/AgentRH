from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from rhhub.application.web import support as s
from rhhub.application.web.routes.users import image

router = APIRouter(prefix="/api/admin/users")


class RoleRequest(BaseModel):
    role: str | None = None


@router.get("")
async def list_users(request: Request):
    actor = await request.app.state.actor(request)
    return [s.user_view(u) for u in await request.app.state.container.admin.list_users(actor)]


@router.get("/{public_id}")
async def get_user(public_id: str, request: Request):
    actor = await request.app.state.actor(request)
    return s.user_view(await request.app.state.container.admin.get_user(actor, s.parse_uuid(public_id)))


@router.patch("/{public_id}/role")
async def set_role(public_id: str, body: RoleRequest, request: Request):
    actor = await request.app.state.actor(request)
    return s.user_view(await request.app.state.container.admin.set_role(actor, s.parse_uuid(public_id), body.role))


@router.delete("/{public_id}", status_code=204)
async def delete_user(public_id: str, request: Request):
    actor = await request.app.state.actor(request)
    await request.app.state.container.admin.delete_user(actor, s.parse_uuid(public_id))
    return Response(status_code=204)


@router.get("/{public_id}/photo")
async def photo(public_id: str, request: Request):
    actor = await request.app.state.actor(request)
    return image(await request.app.state.container.photo_service.get(actor, s.parse_uuid(public_id)))
