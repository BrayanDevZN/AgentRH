from __future__ import annotations

from typing import Any

from fastapi import APIRouter, File, Request, Response, UploadFile
from pydantic import BaseModel

from rhhub.application.web import support as s
from rhhub.domain import exceptions as ex
from rhhub.domain.models import MAX_PHOTO_BYTES
from rhhub.service.user import Update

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


class DeleteRequest(BaseModel):
    password: str | None = None


class ProfileRequest(BaseModel):
    cpf: str | None = None
    age: int | None = None
    gender: str | None = None


def _c(request: Request):
    return request.app.state.container, request.app.state.cookies


async def _view(c, user):
    return s.user_view(user, await c.photo_service.has(user))


def _text(value) -> str:
    if not isinstance(value, str):
        raise ex.Invalid("O valor precisa ser um texto.")
    return value


def _change(body: PatchRequest) -> Update:
    if body.set is None or body.value is None:
        raise ex.Invalid("Informe o campo (set) e o valor (value).")
    v = body.value
    if body.set == "name":
        return Update(name=_text(v))
    if body.set == "age":
        if isinstance(v, bool) or not isinstance(v, int):
            raise ex.Invalid("A idade precisa ser um número.")
        return Update(age=v)
    if body.set == "gender":
        return Update(gender=_text(v))
    if body.set == "cpf":
        return Update(cpf=_text(v))
    if body.set == "two_factor":
        if not isinstance(v, bool):
            raise ex.Invalid("two_factor precisa ser verdadeiro ou falso.")
        return Update(two_factor=v)
    raise ex.Invalid(f"Campo não editável: {body.set}")


@router.post("/sender/signup-code")
async def signup_code(body: SignupCodeRequest, request: Request):
    c, _ = _c(request)
    return s.code_body(await c.auth.request_signup_code(body.name, body.email))


@router.post("/users", status_code=201)
async def signup(body: SignupRequest, request: Request, response: Response):
    c, cookies = _c(request)
    session = await c.auth.register(body.name, body.email, body.cpf, body.age, body.gender, body.password, body.code)
    cookies.open_session(response, session)
    return s.user_view(session.user, False)


@router.get("/setup/status")
async def setup_status(request: Request):
    """Primeiro acesso: true enquanto não existe nenhum administrador (o front mostra a tela /configurar)."""
    c, _ = _c(request)
    return {"setup_required": await c.auth.setup_required()}


@router.post("/setup/admin", status_code=201)
async def setup_admin(body: SignupRequest, request: Request, response: Response):
    """Cria a conta do primeiro administrador. Depois que existe um admin, responde 409. O código de verificação vem de
    POST /api/sender/signup-code, como no cadastro comum."""
    c, cookies = _c(request)
    session = await c.auth.register_admin(body.name, body.email, body.cpf, body.age, body.gender, body.password,
                                          body.code)
    cookies.open_session(response, session)
    return s.user_view(session.user, False)


@router.get("/users/me")
async def me(request: Request):
    c, _ = _c(request)
    return await _view(c, await request.app.state.actor(request))


@router.patch("/users/me")
async def update(body: PatchRequest, request: Request):
    c, _ = _c(request)
    actor = await request.app.state.actor(request)
    return await _view(c, await c.user_service.update(actor.public_id, _change(body)))


@router.put("/users/me/profile")
async def complete_profile(body: ProfileRequest, request: Request):
    """Completa o cadastro (CPF, idade e gênero juntos): o passo que a conta criada com o Google precisa fazer."""
    c, _ = _c(request)
    actor = await request.app.state.actor(request)
    return await _view(c, await c.user_service.complete_profile(actor.public_id, body.cpf, body.age, body.gender))


@router.delete("/users/me", status_code=204)
async def delete(request: Request):
    c, cookies = _c(request)
    actor = await request.app.state.actor(request)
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
async def upload_photo(request: Request, file: UploadFile = File(...)):
    c, _ = _c(request)
    actor = await request.app.state.actor(request)
    await c.photo_service.upload(actor, await s.read_upload(file, MAX_PHOTO_BYTES, "A foto pode ter no máximo 2 MB."))
    return {"status": True}


@router.get("/users/me/photo")
async def photo(request: Request):
    c, _ = _c(request)
    actor = await request.app.state.actor(request)
    return image(await c.photo_service.get(actor, None))


@router.delete("/users/me/photo", status_code=204)
async def delete_photo(request: Request):
    c, _ = _c(request)
    await c.photo_service.remove(await request.app.state.actor(request))
    return Response(status_code=204)


def image(photo) -> Response:
    return Response(photo.content, media_type=photo.content_type, headers={"Cache-Control": "private, no-cache"})
