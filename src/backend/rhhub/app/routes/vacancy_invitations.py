"""Convites de vaga: a empresa convida o dono de um currículo salvo, e ele aceita ou recusa."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

import exceptions as ex
from repository.database.models import ExecutionType
from service.execution import RESUME

from .. import views as v
from ..depends import Actor, Container, parse_id

router = APIRouter(prefix="/api/vacancy-invitations")


class InviteRequest(BaseModel):
    vacancyId: int | None = None
    savedResumeId: int | None = None


async def _view(c, actor, id_: int) -> dict:
    for view in await c.vacancy_invite_service.list_mine(actor):
        if view.invite.id == id_:
            return v.vacancy_invite_view(view)
    raise ex.NotFound("Convite não encontrado.")


@router.post("", status_code=201)
async def invite(body: InviteRequest, actor: Actor, c: Container):
    """A empresa convida o dono de um currículo salvo para uma vaga dela."""
    created = await c.vacancy_invite_service.invite(actor, body.vacancyId, body.savedResumeId)
    return {"id": created.id, "vacancy_id": created.vacancy_id, "status": created.status.value,
            "created_at": v.iso(created.created_at)}


@router.get("/me")
async def mine(actor: Actor, c: Container):
    return [v.vacancy_invite_view(i) for i in await c.vacancy_invite_service.list_mine(actor)]


@router.post("/{id}/accept")
async def accept(id: str, actor: Actor, c: Container):
    """Aceitar é se candidatar à vaga com o currículo do convite; a análise da IA começa em seguida."""
    async with c.execution.track(RESUME, ExecutionType.INSERT):
        done = await c.vacancy_invite_service.accept(actor, parse_id(id))
    return await _view(c, actor, done.id)


@router.post("/{id}/decline")
async def decline(id: str, actor: Actor, c: Container):
    done = await c.vacancy_invite_service.decline(actor, parse_id(id))
    return await _view(c, actor, done.id)
