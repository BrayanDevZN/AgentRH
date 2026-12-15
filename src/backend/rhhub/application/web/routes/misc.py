from __future__ import annotations

from fastapi import APIRouter, Request, Response

from rhhub.application.web import support as s
from rhhub.domain import exceptions as ex

router = APIRouter(prefix="/api")


@router.get("/health")
async def health():
    return {"status": "ok"}


@router.get("/notifications")
async def inbox(request: Request):
    actor = await request.app.state.actor(request)
    box = await request.app.state.container.notification_service.inbox(actor)
    return {"items": [s.notification_view(n) for n in box.items], "unread": box.unread}


@router.post("/notifications/read-all", status_code=204)
async def read_all(request: Request):
    actor = await request.app.state.actor(request)
    await request.app.state.container.notification_service.mark_all_read(actor)
    return Response(status_code=204)


@router.post("/notifications/{id}/read")
async def read(id: str, request: Request):
    actor = await request.app.state.actor(request)
    found = await request.app.state.container.notification_service.mark_read(actor, s.parse_id(id, "Id"))
    if not found:
        raise ex.NotFound("Aviso não encontrado.")
    return {"status": True}
