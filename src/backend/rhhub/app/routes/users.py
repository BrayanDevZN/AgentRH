"""Cadastro, primeiro acesso, perfil e foto do usuário."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Request, Response, UploadFile
from pydantic import BaseModel

import exceptions as ex
from service.photo import MAX_PHOTO_BYTES
from service.user import Update

from .. import views as v
from ..depends import Actor, Container, CookieJar, read_upload

router = APIRouter(prefix="/api")


class SignupCodeRequest(BaseModel):
    name: str | None = None
    email: str | None = None


class SignupRequest(BaseModel):
    name: str | None = None
    email: str | None = None
    cpf: str | None = None
    age: int | None = None
    gender: str | None = None
    password: str | None = None
    code: str | None = None


class PatchRequest(BaseModel):
    set: str | None = None
    value: Any = None


class ProfileRequest(BaseModel):
    cpf: str | None = None
    age: int | None = None
    gender: str | None = None


async def _view(c, user) -> dict:
    return v.user_view(user, await c.photo_service.has(user))


def _text(value) -> str:
    if not isinstance(value, str):
        raise ex.Invalid("O valor precisa ser um texto.")
    return value


def _change(body: PatchRequest) -> Update:
    if body.set is None or body.value is None:
        raise ex.Invalid("Informe o campo (set) e o valor (value).")
    value = body.value
    if body.set == "name":
        return Update(name=_text(value))
    if body.set == "age":
        if isinstance(value, bool) or not isinstance(value, int):
            raise ex.Invalid("A idade precisa ser um número.")
        return Update(age=value)
    if body.set == "gender":
        return Update(gender=_text(value))
    if body.set == "cpf":
        return Update(cpf=_text(value))
    if body.set == "two_factor":
        if not isinstance(value, bool):
            raise ex.Invalid("two_factor precisa ser verdadeiro ou falso.")
        return Update(two_factor=value)
    raise ex.Invalid(f"Campo não editável: {body.set}")


def image(photo) -> Response:
    return Response(photo.content, media_type=photo.content_type, headers={"Cache-Control": "private, no-cache"})


@router.post("/sender/signup-code")
async def signup_code(body: SignupCodeRequest, c: Container):
    return v.code_body(await c.auth.request_signup_code(body.name, body.email))


@router.post("/users", status_code=201)
async def signup(body: SignupRequest, response: Response, c: Container, cookies: CookieJar):
    session = await c.auth.register(body.name, body.email, body.cpf, body.age, body.gender, body.password, body.code)
    cookies.open_session(response, session)
    return v.user_view(session.user, False)


@router.get("/setup/status")
async def setup_status(c: Container):
    """Primeiro acesso: true enquanto não existe nenhum administrador (o front mostra a tela /configurar)."""
    return {"setup_required": await c.auth.setup_required()}


@router.post("/setup/admin", status_code=201)
async def setup_admin(body: SignupRequest, response: Response, c: Container, cookies: CookieJar):
    """Cria o primeiro administrador. Depois que existe um, responde 409. O código vem de /sender/signup-code."""
    session = await c.auth.register_admin(body.name, body.email, body.cpf, body.age, body.gender, body.password,
                                          body.code)
    cookies.open_session(response, session)
    return v.user_view(session.user, False)


@router.get("/users/me")
async def me(actor: Actor, c: Container):
    return await _view(c, actor)


@router.patch("/users/me")
async def update(body: PatchRequest, actor: Actor, c: Container):
    return await _view(c, await c.user_service.update(actor.public_id, _change(body)))


@router.put("/users/me/profile")
async def complete_profile(body: ProfileRequest, actor: Actor, c: Container):
    """Completa o cadastro (CPF, idade e gênero juntos): o passo que a conta criada com o Google precisa fazer."""
    return await _view(c, await c.user_service.complete_profile(actor.public_id, body.cpf, body.age, body.gender))


@router.delete("/users/me", status_code=204)
async def delete(request: Request, actor: Actor, c: Container, cookies: CookieJar):
    try:
        raw = await request.json()
    except ValueError:
        raw = None
    password = raw.get("password") if isinstance(raw, dict) else None
    await c.user_service.delete_own(actor.public_id, password)
    response = Response(status_code=204)
    cookies.clear_session(response)
    return response


@router.put("/users/me/photo")
async def upload_photo(actor: Actor, c: Container, file: UploadFile = File(...)):
    await c.photo_service.upload(actor, await read_upload(file, MAX_PHOTO_BYTES, "A foto pode ter no máximo 2 MB."))
    return {"status": True}


@router.get("/users/me/photo")
async def photo(actor: Actor, c: Container):
    return image(await c.photo_service.get(actor, None))


@router.delete("/users/me/photo", status_code=204)
async def delete_photo(actor: Actor, c: Container):
    await c.photo_service.remove(actor)
    return Response(status_code=204)
