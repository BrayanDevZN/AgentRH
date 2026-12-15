from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from pydantic import BaseModel

from rhhub.application.web import support as s
from rhhub.service.resume import MAX_BYTES

router = APIRouter(prefix="/api/saved-resumes")


class RenameRequest(BaseModel):
    title: str | None = None


def _c(request: Request):
    return request.app.state.container


@router.get("")
async def list_mine(request: Request):
    actor = await request.app.state.actor(request)
    return [s.saved_resume_view(r) for r in await _c(request).saved_resume_service.list(actor)]


@router.post("", status_code=201)
async def create(request: Request, title: str = Form(...), file: UploadFile = File(...)):
    """multipart: title (o nome escolhido) e file (PDF ou DOCX)."""
    actor = await request.app.state.actor(request)
    data = await s.read_upload(file, MAX_BYTES, "O currículo pode ter no máximo 5 MB.")
    return s.saved_resume_view(await _c(request).saved_resume_service.create(actor, title, file.filename, data))


@router.patch("/{id}")
async def rename(id: str, body: RenameRequest, request: Request):
    actor = await request.app.state.actor(request)
    return s.saved_resume_view(await _c(request).saved_resume_service.rename(actor, s.parse_id(id, "Id"), body.title))


@router.get("/{id}/file")
async def file(id: str, request: Request):
    actor = await request.app.state.actor(request)
    f = await _c(request).saved_resume_service.file(actor, s.parse_id(id, "Id"))
    return Response(f.content, media_type=f.content_type, headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f.file_name)}"})


@router.delete("/{id}", status_code=204)
async def delete(id: str, request: Request):
    actor = await request.app.state.actor(request)
    await _c(request).saved_resume_service.delete(actor, s.parse_id(id, "Id"))
    return Response(status_code=204)
