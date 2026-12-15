"""A API: rotas sob /api, filtros (segurança, CORS, login, limite de requisições) e erros padronizados.

Ordem dos filtros, de fora para dentro: cabeçalhos de segurança, CORS, autenticação, limite de requisições.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.cors import CORSMiddleware

from rhhub import container as container_mod
from rhhub.application.web import support as s
from rhhub.application.web.routes import admin, auth, candidates, companies, google, misc, recommendations, resumes, saved_resumes, users, vacancies, vacancy_invitations
from rhhub.domain import exceptions as ex
from rhhub.domain.auth import TokenType
from rhhub.domain.models import utcnow
from rhhub.infra.config.settings import Settings
from rhhub.infra.email.sender import EmailException

log = logging.getLogger("rhhub.web")

PUBLIC = {"GET /api/setup/status", "POST /api/setup/admin", "POST /api/sender/signup-code", "POST /api/users", "POST /api/auth/login", "POST /api/auth/2fa/send",
          "POST /api/auth/2fa/verify", "POST /api/auth/refresh", "POST /api/auth/logout",
          "POST /api/auth/password/reset-code", "POST /api/auth/password/reset", "GET /api/auth/providers",
          "GET /api/health"}
SENSITIVE_LIMIT = 10


def is_public(method: str, path: str) -> bool:
    return f"{method} {path}" in PUBLIC or not path.startswith("/api/")


def client_ip(request: Request) -> str:
    """Atrás de um proxy o IP real é o último da lista X-Forwarded-For (o que o próprio proxy acrescentou)."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded and forwarded.strip():
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def create_app(settings: Settings | None = None, container: container_mod.Container | None = None,
               start_container: bool = True) -> FastAPI:
    settings = settings or Settings.from_env()
    c = container or container_mod.build(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if start_container:
            await c.start()
        yield
        await c.close()

    app = FastAPI(title="RhHub", docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None,
                  lifespan=lifespan)
    app.state.container = c
    app.state.cookies = s.Cookies(settings.secure_cookies, settings.cookie_same_site)

    async def actor(request: Request):
        public_id = getattr(request.state, s.USER_ATTRIBUTE, None)
        if public_id is None:
            raise ex.Unauthorized("Faça login para continuar.")
        return await c.user_service.identity(public_id)

    app.state.actor = actor

    # ---- erros ----
    @app.exception_handler(ex.DomainException)
    async def domain_error(request: Request, error: ex.DomainException):
        return s.error_response(request, error.status, error.message)

    @app.exception_handler(EmailException)
    async def email_error(request: Request, error: EmailException):
        log.error("Falha no envio de e-mail: %s", error)
        return s.error_response(request, 502, "Não foi possível enviar o e-mail agora. Tente de novo.")

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException):
        message = s.friendly(error.status_code) if 400 <= error.status_code < 500 else "Erro inesperado."
        return s.error_response(request, error.status_code, message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        return s.error_response(request, 400, "Corpo da requisição inválido.")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception):
        log.error("Erro inesperado em %s %s", request.method, request.url.path, exc_info=error)
        return s.error_response(request, 500, "Erro inesperado. Tente de novo.")

    # ---- filtros (o último registrado é o mais externo) ----
    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        path = request.url.path
        if request.method == "OPTIONS" or path == "/api/health":
            return await call_next(request)
        user = getattr(request.state, s.USER_ATTRIBUTE, None)
        public_route = user is None
        sensitive = public_route and request.method == "POST"
        key = f"ip:{client_ip(request)}" + (f":{path}" if sensitive else "") if public_route else f"user:{user}"
        limit = min(SENSITIVE_LIMIT, settings.rate_limit) if sensitive else settings.rate_limit
        try:
            await c.rate_limiter.check("global", settings.global_rate_limit)
            await c.rate_limiter.check(key, limit)
        except ex.DomainException as e:
            return s.error_response(request, e.status, e.message)
        except Exception as e:  # noqa: BLE001 - sem Redis o limite não pode derrubar a API
            log.warning("Limite de requisições indisponível: %r", e)
        return await call_next(request)

    @app.middleware("http")
    async def authentication(request: Request, call_next):
        """Tudo em /api exige o cookie X-user_token válido, menos as rotas públicas."""
        if request.method == "OPTIONS" or is_public(request.method, request.url.path):
            return await call_next(request)
        try:
            claims = c.jwt.verify(request.cookies.get(TokenType.ACCESS.cookie), TokenType.ACCESS, utcnow())
        except ex.DomainException as e:
            return s.error_response(request, e.status, e.message)
        setattr(request.state, s.USER_ATTRIBUTE, claims.subject)
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=True,
                       allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
                       allow_headers=["Content-Type", "Accept"], max_age=3600)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        try:
            response = await call_next(request)
        except Exception as error:  # noqa: BLE001
            log.error("Erro inesperado em %s %s", request.method, request.url.path, exc_info=error)
            response = s.error_response(request, 500, "Erro inesperado. Tente de novo.")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    for module in (misc, auth, users, admin, companies, vacancies, resumes, saved_resumes, candidates, vacancy_invitations,
                   recommendations, google):
        app.include_router(module.router)
    return app
