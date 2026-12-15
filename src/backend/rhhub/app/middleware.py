"""Filtros da API. Ordem, de fora para dentro: cabeçalhos de segurança, CORS, autenticação, limite de requisições."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import FastAPI, Request
from starlette.middleware.cors import CORSMiddleware

import exceptions as ex
from auth import TokenType
from config.settings import Settings
from logs import log as _log

from .depends import USER_ATTRIBUTE
from .handlers import UNEXPECTED, error_response

log = _log.getChild("app.middleware")

PUBLIC = {"GET /api/setup/status", "POST /api/setup/admin", "POST /api/sender/signup-code", "POST /api/users",
          "POST /api/auth/login", "POST /api/auth/2fa/send", "POST /api/auth/2fa/verify", "POST /api/auth/refresh",
          "POST /api/auth/logout", "POST /api/auth/password/reset-code", "POST /api/auth/password/reset",
          "GET /api/auth/providers", "GET /api/health"}
SENSITIVE_LIMIT = 10


def is_public(method: str, path: str) -> bool:
    return f"{method} {path}" in PUBLIC or not path.startswith("/api/")


def client_ip(request: Request) -> str:
    """Atrás de um proxy o IP real é o último da lista X-Forwarded-For (o que o próprio proxy acrescentou)."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded and forwarded.strip():
        return forwarded.split(",")[-1].strip()
    return request.client.host if request.client else "unknown"


def install(app: FastAPI, settings: Settings, container) -> None:
    """O último registrado é o mais externo."""

    @app.middleware("http")
    async def rate_limit(request: Request, call_next):
        path = request.url.path
        if request.method == "OPTIONS" or path == "/api/health":
            return await call_next(request)
        user = getattr(request.state, USER_ATTRIBUTE, None)
        public_route = user is None
        sensitive = public_route and request.method == "POST"
        key = f"ip:{client_ip(request)}" + (f":{path}" if sensitive else "") if public_route else f"user:{user}"
        limit = min(SENSITIVE_LIMIT, settings.rate_limit) if sensitive else settings.rate_limit
        try:
            await container.cache.check_rate_limit("global", settings.global_rate_limit)
            await container.cache.check_rate_limit(key, limit)
        except ex.TooManyRequests as e:
            return error_response(request, e.status, e.message)
        except Exception as e:  # noqa: BLE001 - sem Redis o limite não pode derrubar a API
            log.warning("Limite de requisições indisponível: %r", e)
        return await call_next(request)

    @app.middleware("http")
    async def authentication(request: Request, call_next):
        """Tudo em /api exige o cookie X-user_token válido, menos as rotas públicas."""
        if request.method == "OPTIONS" or is_public(request.method, request.url.path):
            return await call_next(request)
        try:
            claims = container.jwt.verify(request.cookies.get(TokenType.ACCESS.cookie), TokenType.ACCESS,
                                          datetime.now(timezone.utc))
        except ex.AppException as e:
            return error_response(request, e.status, e.message)
        setattr(request.state, USER_ATTRIBUTE, claims.subject)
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
            response = error_response(request, 500, UNEXPECTED)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response
