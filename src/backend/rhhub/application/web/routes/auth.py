from __future__ import annotations

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel

from rhhub.application.web import support as s
from rhhub.domain import exceptions as ex
from rhhub.domain.auth import TokenType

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


def _c(request: Request):
    return request.app.state.container, request.app.state.cookies


@router.post("/login")
async def login(body: LoginRequest, request: Request, response: Response):
    c, cookies = _c(request)
    result = await c.auth.login(body.email, body.password)
    if result.two_factor_required:
        cookies.set(response, TokenType.TWO_FACTOR, result.two_factor_token)
        return {"auth": "required"}
    cookies.open_session(response, result.session)
    return {"auth": False}


@router.post("/2fa/send")
async def send_two_factor(request: Request):
    c, _ = _c(request)
    return s.code_body(await c.auth.send_two_factor_code(request.cookies.get(TokenType.TWO_FACTOR.cookie)))


@router.post("/2fa/verify")
async def verify_two_factor(body: CodeRequest, request: Request, response: Response):
    c, cookies = _c(request)
    session = await c.auth.verify_two_factor(request.cookies.get(TokenType.TWO_FACTOR.cookie), body.code)
    cookies.expire(response, TokenType.TWO_FACTOR)
    cookies.open_session(response, session)
    return s.user_view(session.user)


@router.post("/refresh")
async def refresh(request: Request, response: Response):
    c, cookies = _c(request)
    access = await c.auth.refresh(request.cookies.get(TokenType.REFRESH.cookie))
    cookies.set(response, TokenType.ACCESS, access)
    return {"status": True}


@router.post("/logout")
async def logout(request: Request):
    """Sempre apaga os cookies, mesmo com o token de acesso vencido (aí identifica a pessoa pelo refresh token)."""
    c, cookies = _c(request)
    who = None
    for type_ in (TokenType.ACCESS, TokenType.REFRESH):
        try:
            who = c.jwt.verify(request.cookies.get(type_.cookie), type_, _now()).subject
            break
        except ex.DomainException:
            continue
    response = Response(status_code=200)
    cookies.clear_session(response)
    if who is not None:
        await c.auth.logout(who)
    return response


@router.patch("/password")
async def change_password(body: PasswordChange, request: Request, response: Response):
    c, cookies = _c(request)
    actor = await request.app.state.actor(request)
    await c.auth.change_password(actor.public_id, body.password, body.newPassword)
    cookies.clear_session(response)  # a troca encerra as sessões: entra de novo com a senha nova
    return {"status": True}


@router.post("/password/reset-code")
async def reset_code(body: EmailRequest, request: Request):
    c, _ = _c(request)
    return s.code_body(await c.auth.request_password_reset(body.email))


@router.post("/password/reset")
async def reset(body: PasswordReset, request: Request):
    c, _ = _c(request)
    await c.auth.reset_password(body.email, body.code, body.newPassword)
    return {"status": True}


@router.get("/providers")
async def providers(request: Request):
    c, _ = _c(request)
    return {"google": c.auth.google_enabled()}


def _now():
    from rhhub.domain.models import utcnow

    return utcnow()
