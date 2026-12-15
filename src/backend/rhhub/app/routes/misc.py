"""Saúde da API e avisos (o sino do app)."""

from __future__ import annotations

from fastapi import APIRouter, Response

from .. import views as v
from ..depends import Actor, Container, parse_id

router = APIRouter(prefix="/api")


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.get("/notifications")
async def inbox(actor: Actor, c: Container):
    box = await c.notification_service.inbox(actor)
    return {"items": [v.notification_view(n) for n in box.items], "unread": box.unread}


@router.post("/notifications/read-all", status_code=204)
async def read_all(actor: Actor, c: Container):
    await c.notification_service.mark_all_read(actor)
    return Response(status_code=204)


@router.post("/notifications/{id}/read")
async def read(id: str, actor: Actor, c: Container):
    await c.notification_service.mark_read(actor, parse_id(id))  # NotFound vira 404
    return {"status": True}
