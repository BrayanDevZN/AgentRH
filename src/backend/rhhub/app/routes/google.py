"""Login com Google. Com GOOGLE_OAUTH_ENABLED=false, as duas rotas respondem 404."""

from __future__ import annotations

import hmac
import re
import secrets
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

import exceptions as ex
from logs import log as _log

from ..cookies import OAUTH_STATE
from ..depends import Container, CookieJar

log = _log.getChild("app.routes.google")
router = APIRouter()
SIGNUP, LOGIN, SETUP = "signup", "login", "setup"


def reason_of(failure: BaseException) -> str:
    """Código curto do motivo (sem dado sensível) para a tela de login."""
    if isinstance(failure, ex.GoogleLoginFailure):
        return failure.reason
    if isinstance(failure, ex.Conflict):
        return "already_set_up"
    if isinstance(failure, ex.NotFound):
        return "no_account"
    if isinstance(failure, ex.Forbidden):
        return "not_gmail"
    if isinstance(failure, ex.Unauthorized):
        return "email_not_verified"
    return "server_error:" + type(failure).__name__


@router.get("/oauth2/authorization/google")
async def start(c: Container, cookies: CookieJar, mode: str | None = None):
    """?mode=setup cria o primeiro administrador (só enquanto não existe nenhum); ?mode=signup cria a conta se ela não
    existir; sem isso, ou com mode=login, só entra quem já tem conta. O modo viaja no state, que o cookie confere."""
    state = (mode if mode in (SIGNUP, SETUP) else LOGIN) + "." + secrets.token_urlsafe(24)
    url = c.auth.google_authorization_url(state)  # 404 se estiver desligado
    response = RedirectResponse(url, status_code=302)
    cookies.state(response, state)
    return response


@router.get("/login/oauth2/code/google")
async def callback(request: Request, c: Container, cookies: CookieJar, code: str | None = None,
                   state: str | None = None, error: str | None = None):
    if not c.auth.google_enabled():
        raise ex.NotFound("Login com Google desativado.")
    expected = request.cookies.get(OAUTH_STATE)

    def failed(reason: str) -> RedirectResponse:
        response = RedirectResponse(c.settings.home_url + "login?error=google&reason=" + quote(reason, safe=""),
                                    status_code=302)
        cookies.state(response, "", clear=True)
        return response

    if expected is None or state is None or not hmac.compare_digest(expected.encode(), state.encode()):
        log.warning("Login com Google recusado: o state não confere (cookie %s, parâmetro %s)",
                    "ausente" if expected is None else "presente", "ausente" if state is None else "presente")
        return failed("state")
    if error and error.strip():  # o usuário cancelou ou o Google recusou antes de devolver o code
        log.warning("Login com Google recusado pelo Google: %s", error)
        return failed("google_" + re.sub(r"[^a-z_]", "", error.lower()))
    if not code or not code.strip():
        log.warning("Login com Google recusado: o Google voltou sem code")
        return failed("no_code")
    try:
        if state.startswith(SETUP + "."):
            session = await c.auth.setup_with_google(code)
        else:
            session = await c.auth.login_with_google(code, state.startswith(SIGNUP + "."))
    except Exception as failure:  # noqa: BLE001 - qualquer falha vira um código curto para a tela de login
        reason = reason_of(failure)
        log.warning("Login com Google recusado (%s): %s", reason, failure)
        return failed(reason)
    response = RedirectResponse(c.settings.home_url, status_code=302)
    cookies.state(response, "", clear=True)
    cookies.open_google_session(response, session)
    return response
