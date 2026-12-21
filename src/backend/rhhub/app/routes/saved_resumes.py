"""Currículos salvos do candidato."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, Response, UploadFile
from pydantic import BaseModel

from service.resume import MAX_BYTES

from .. import views as v
from ..depends import Actor, Container, parse_id, read_upload
from .resumes import attachment

router = APIRouter(prefix="/api/saved-resumes")


class RenameRequest(BaseModel):
    title: str | None = None


@router.get("")
async def list_mine(actor: Actor, c: Container):
    return [v.saved_resume_view(r) for r in await c.saved_resume_service.list(actor)]


@router.post("", status_code=201)
async def create(actor: Actor, c: Container, title: str = Form(...), file: UploadFile = File(...)):
    """multipart: title (o nome escolhido) e file (PDF ou DOCX)."""
    data = await read_upload(file, MAX_BYTES, "O currículo pode ter no máximo 5 MB.")
    return v.saved_resume_view(await c.saved_resume_service.create(actor, title, file.filename, data))


@router.patch("/{id}")
async def rename(id: str, body: RenameRequest, actor: Actor, c: Container):
    return v.saved_resume_view(await c.saved_resume_service.rename(actor, parse_id(id), body.title))


@router.get("/{id}/file")
async def file(id: str, actor: Actor, c: Container, inline: bool = False):
    """Com inline=true o navegador abre o arquivo em vez de baixar (PDF)."""
    found = await c.saved_resume_service.file(actor, parse_id(id))
    return attachment(found, "inline") if inline else attachment(found)


@router.delete("/{id}", status_code=204)
async def delete(id: str, actor: Actor, c: Container):
    await c.saved_resume_service.delete(actor, parse_id(id))
    return Response(status_code=204)
