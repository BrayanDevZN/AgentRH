from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel

from rhhub.application.web import support as s

router = APIRouter(prefix="/api/vacancy-invitations")


class InviteRequest(BaseModel):
    vacancyId: int | None = None
    savedResumeId: int | None = None


def _c(request: Request):
    return request.app.state.container


@router.post("", status_code=201)
async def invite(body: InviteRequest, request: Request):
    """A empresa convida o dono de um currículo salvo para uma vaga dela."""
    actor = await request.app.state.actor(request)
    created = await _c(request).vacancy_invite_service.invite(actor, body.vacancyId, body.savedResumeId)
    return s.vacancy_invite_view(created)


@router.get("/me")
async def mine(request: Request):
    actor = await request.app.state.actor(request)
    service = _c(request).vacancy_invite_service
    return [s.vacancy_invite_view(i) for i in await service.list_mine(actor)]


@router.post("/{id}/accept")
async def accept(id: str, request: Request):
    """Aceitar é se candidatar à vaga com o currículo do convite; a análise da IA começa em seguida."""
    actor = await request.app.state.actor(request)
    return s.vacancy_invite_view(await _c(request).vacancy_invite_service.accept(actor, s.parse_id(id, "Id")))


@router.post("/{id}/decline")
async def decline(id: str, request: Request):
    actor = await request.app.state.actor(request)
    return s.vacancy_invite_view(await _c(request).vacancy_invite_service.decline(actor, s.parse_id(id, "Id")))
