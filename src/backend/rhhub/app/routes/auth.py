"""Login, 2FA, refresh, logout e senha."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

import exceptions as ex
from auth import TokenType

from .. import views as v
from ..depends import Actor, Container, CookieJar

router = APIRouter(prefix="/api/auth")


class LoginRequest(BaseModel):
    email: str | None = None
    password: str | None = None


class CodeRequest(BaseModel):
    code: str | None = None


class EmailRequest(BaseModel):
    email: str | None = None


class PasswordChange(BaseModel):
    password: str | None = None
    newPassword: str | None = None


class PasswordReset(BaseModel):
    email: str | None = None
    code: str | None = None
    newPassword: str | None = None


@router.post("/login")
async def login(body: LoginRequest, response: Response, c: Container, cookies: CookieJar):
    result = await c.auth.login(body.email, body.password)
    if result.two_factor_required:
        cookies.set(response, TokenType.TWO_FACTOR, result.two_factor_token)
        return {"auth": "required"}
    cookies.open_session(response, result.session)
    return {"auth": False}


@router.post("/2fa/send")
async def send_two_factor(request: Request, c: Container):
    return v.code_body(await c.auth.send_two_factor_code(request.cookies.get(TokenType.TWO_FACTOR.cookie)))


@router.post("/2fa/verify")
async def verify_two_factor(body: CodeRequest, request: Request, response: Response, c: Container,
                            cookies: CookieJar):
    session = await c.auth.verify_two_factor(request.cookies.get(TokenType.TWO_FACTOR.cookie), body.code)
    cookies.expire(response, TokenType.TWO_FACTOR)
    cookies.open_session(response, session)
    return v.user_view(session.user)


@router.post("/refresh")
async def refresh(request: Request, response: Response, c: Container, cookies: CookieJar):
    access = await c.auth.refresh(request.cookies.get(TokenType.REFRESH.cookie))
    cookies.set(response, TokenType.ACCESS, access)
    return {"status": True}


@router.post("/logout")
async def logout(request: Request, c: Container, cookies: CookieJar):
    """Sempre apaga os cookies, mesmo com o token de acesso vencido (aí identifica a pessoa pelo refresh token)."""
    who = None
    for type_ in (TokenType.ACCESS, TokenType.REFRESH):
        try:
            who = c.jwt.verify(request.cookies.get(type_.cookie), type_, datetime.now(timezone.utc)).subject
            break
        except ex.AppException:
            continue
    response = Response(status_code=200)
    cookies.clear_session(response)
    if who is not None:
        await c.auth.logout(who)
    return response


@router.patch("/password")
async def change_password(body: PasswordChange, response: Response, actor: Actor, c: Container, cookies: CookieJar):
    await c.auth.change_password(actor.public_id, body.password, body.newPassword)
    cookies.clear_session(response)  # a troca encerra as sessões: entra de novo com a senha nova
    return {"status": True}


@router.post("/password/reset-code")
async def reset_code(body: EmailRequest, c: Container):
    return v.code_body(await c.auth.request_password_reset(body.email))


@router.post("/password/reset")
async def reset(body: PasswordReset, c: Container):
    await c.auth.reset_password(body.email, body.code, body.newPassword)
    return {"status": True}


@router.get("/providers")
async def providers(c: Container):
    return {"google": c.auth.google_enabled()}
