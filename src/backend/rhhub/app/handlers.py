"""Tratamento de erros: todo erro vira {status, error, message, path}, sem detalhe interno nos 500."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

import exceptions as ex
from logs import log as _log

log = _log.getChild("app.handlers")

REASONS = {400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
           409: "Conflict", 413: "Payload Too Large", 415: "Unsupported Media Type", 422: "Unprocessable Entity",
           429: "Too Many Requests", 500: "Internal Server Error", 502: "Bad Gateway", 503: "Service Unavailable"}
FRIENDLY = {404: "Rota não encontrada.", 405: "Método não permitido.", 415: "Tipo de conteúdo não suportado.",
            413: "Arquivo grande demais."}
UNEXPECTED = "Erro inesperado. Tente de novo."


def error_response(request: Request, status: int, message: str) -> JSONResponse:
    return JSONResponse({"status": status, "error": REASONS.get(status, "Error"), "message": message,
                         "path": request.url.path}, status_code=status)


def friendly(status: int) -> str:
    return FRIENDLY.get(status, "Requisição inválida.")


def install(app: FastAPI) -> None:
    @app.exception_handler(ex.ExternalServiceError)
    async def external_error(request: Request, error: ex.ExternalServiceError):
        log.error("Falha em serviço externo em %s %s: %s", request.method, request.url.path, error.message)
        return error_response(request, error.status, "Não foi possível concluir agora. Tente de novo.")

    @app.exception_handler(ex.AppException)
    async def app_error(request: Request, error: ex.AppException):
        if error.status >= 500:
            log.error("%s em %s %s: %s", type(error).__name__, request.method, request.url.path, error.message)
        else:
            log.info("%s em %s %s: %s", type(error).__name__, request.method, request.url.path, error.message)
        return error_response(request, error.status, error.message)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, error: StarletteHTTPException):
        message = friendly(error.status_code) if 400 <= error.status_code < 500 else "Erro inesperado."
        return error_response(request, error.status_code, message)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError):
        log.info("Corpo inválido em %s %s", request.method, request.url.path)
        return error_response(request, 400, "Corpo da requisição inválido.")

    @app.exception_handler(Exception)
    async def unexpected(request: Request, error: Exception):
        log.error("Erro inesperado em %s %s", request.method, request.url.path, exc_info=error)
        return error_response(request, 500, UNEXPECTED)
