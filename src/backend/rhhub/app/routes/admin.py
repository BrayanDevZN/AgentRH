"""Administração de usuários (só administradores)."""

from __future__ import annotations

from fastapi import APIRouter, Response
from pydantic import BaseModel

from .. import views as v
from ..depends import Actor, Container, parse_uuid
from .users import image

router = APIRouter(prefix="/api/admin/users")


class RoleRequest(BaseModel):
    role: str | None = None


@router.get("")
async def list_users(actor: Actor, c: Container):
    return [v.user_view(u) for u in await c.admin.list_users(actor)]


@router.get("/{public_id}")
async def get_user(public_id: str, actor: Actor, c: Container):
    return v.user_view(await c.admin.get_user(actor, parse_uuid(public_id)))


@router.patch("/{public_id}/role")
async def set_role(public_id: str, body: RoleRequest, actor: Actor, c: Container):
    return v.user_view(await c.admin.set_role(actor, parse_uuid(public_id), body.role))


@router.delete("/{public_id}", status_code=204)
async def delete_user(public_id: str, actor: Actor, c: Container):
    await c.admin.delete_user(actor, parse_uuid(public_id))
    return Response(status_code=204)


@router.get("/{public_id}/photo")
async def photo(public_id: str, actor: Actor, c: Container):
    return image(await c.photo_service.get(actor, parse_uuid(public_id)))
