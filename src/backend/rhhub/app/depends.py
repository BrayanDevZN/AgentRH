"""Dependências das rotas (`Depends`): o container, os cookies, o usuário logado e a leitura da entrada."""

from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import Depends, Request, UploadFile

import exceptions as ex
from logs import log as _log
from repository.database.models import User

from .cookies import Cookies

log = _log.getChild("app.depends")

USER_ATTRIBUTE = "rhhub_public_id"  # o middleware de autenticação guarda aqui o dono do token


def get_container(request: Request):
    return request.app.state.container


def get_cookies(request: Request) -> Cookies:
    return request.app.state.cookies


async def current_user(request: Request, container=Depends(get_container)) -> User:
    """O usuário logado. Levanta Unauthorized se a requisição não passou pela autenticação."""
    public_id = getattr(request.state, USER_ATTRIBUTE, None)
    if public_id is None:
        raise ex.Unauthorized("Faça login para continuar.")
    return await container.user_service.identity(public_id)


Container = Annotated[object, Depends(get_container)]
CookieJar = Annotated[Cookies, Depends(get_cookies)]
Actor = Annotated[User, Depends(current_user)]


# ---- entrada ----
def parse_id(raw: str | None, what: str = "Id") -> int:
    try:
        return int(str(raw).strip())
    except (ValueError, TypeError):
        raise ex.Invalid(f"{what} inválido.") from None


def parse_uuid(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except (ValueError, AttributeError, TypeError):
        raise ex.Invalid("Identificador inválido.") from None


async def read_upload(file: UploadFile | None, max_bytes: int, too_big: str) -> bytes:
    """Lê o arquivo na memória, recusando o que passar de max_bytes sem carregar o resto."""
    if file is None:
        return b""
    data = await file.read(max_bytes + 1)
    if len(data) > max_bytes:
        log.warning("Upload recusado: passou de %d bytes", max_bytes)
        raise ex.Invalid(too_big)
    return data
