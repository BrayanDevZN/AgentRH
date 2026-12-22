"""Assistente: conversas com nome, mensagens (com anexo) e a resposta da IA em stream."""

from __future__ import annotations

from fastapi import APIRouter, File, Form, Response, UploadFile
from pydantic import BaseModel

from .. import views as v
from ..depends import Actor, Container, parse_id, read_upload
from ..stream import ndjson

router = APIRouter(prefix="/api/assistant")

MAX_UPLOAD_BYTES = 10 * 1024 * 1024


class ConversationRequest(BaseModel):
    name: str | None = None


@router.get("/conversations")
async def conversations(actor: Actor, c: Container):
    return [v.conversation_view(item) for item in await c.assistant_service.list(actor)]


@router.post("/conversations", status_code=201)
async def create_conversation(body: ConversationRequest, actor: Actor, c: Container):
    return v.conversation_view(await c.assistant_service.create(actor, body.name))


@router.patch("/conversations/{id}")
async def rename_conversation(id: str, body: ConversationRequest, actor: Actor, c: Container):
    return v.conversation_view(await c.assistant_service.rename(actor, parse_id(id, "Conversa"), body.name))


@router.delete("/conversations/{id}", status_code=204)
async def delete_conversation(id: str, actor: Actor, c: Container):
    await c.assistant_service.delete(actor, parse_id(id, "Conversa"))
    return Response(status_code=204)


@router.get("/conversations/{id}/messages")
async def messages(id: str, actor: Actor, c: Container):
    return [v.chat_view(chat, files) for chat, files in await c.assistant_service.history(actor, parse_id(id, "Conversa"))]


@router.post("/conversations/{id}/messages")
async def send(id: str, actor: Actor, c: Container, text: str | None = Form(None), file: UploadFile | None = File(None)):
    """multipart: text e, opcional, file (PDF, DOCX, imagem ou áudio, que é transcrito). Responde em NDJSON: `tool`, `renamed`, `answer` (com `transcript` no áudio), `done`;
    uma falha depois que o stream começa chega como `error`."""
    upload = None
    if file is not None and file.filename:
        upload = (await read_upload(file, MAX_UPLOAD_BYTES, "O arquivo pode ter no máximo 10 MB."), file.filename)
    turn = await c.assistant_service.prepare(actor, parse_id(id, "Conversa"), text, upload)
    return ndjson(c.assistant_service.stream(actor, turn), f"Assistente para {actor.email}")


class PermissionRequest(BaseModel):
    id: str | None = None  # sem id, vale para todos os pedidos
    allow: bool


@router.get("/conversations/{id}/permission")
async def permissions(id: str, actor: Actor, c: Container):
    return await c.assistant_service.permissions(actor, parse_id(id, "Conversa"))


@router.post("/conversations/{id}/permission")
async def decide(id: str, body: PermissionRequest, actor: Actor, c: Container):
    """O clique em Permitir ou Não permitir."""
    return await c.assistant_service.decide(actor, parse_id(id, "Conversa"), body.id, body.allow)


@router.get("/conversations/{id}/form")
async def form(id: str, actor: Actor, c: Container):
    return await c.assistant_service.form(actor, parse_id(id, "Conversa"))


@router.get("/files/{id}")
async def download(id: str, actor: Actor, c: Container):
    file = await c.assistant_service.file(actor, parse_id(id, "Arquivo"))
    return Response(file.content, media_type=file.content_type, headers={
        "Cache-Control": "private, max-age=300", "Content-Disposition": f'inline; filename="{file.id}"',
        "X-Content-Type-Options": "nosniff"})
