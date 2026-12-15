"""Erros de negócio. A camada de apresentação traduz cada subtipo para um código HTTP."""


class AppException(Exception):
    status = 500

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class Invalid(AppException):
    status = 400


class Unauthorized(AppException):
    status = 401


class Forbidden(AppException):
    status = 403


class NotFound(AppException):
    status = 404


class Conflict(AppException):
    status = 409


class Unprocessable(AppException):
    status = 422


class TooManyRequests(AppException):
    status = 429


class ServiceUnavailable(AppException):
    """Recurso não configurado ou fora do ar (e-mail sem credenciais, por exemplo)."""
    status = 503


class ExternalServiceError(AppException):
    """Falha ao falar com um serviço externo (SMTP, Google, IA...)."""
    status = 502


class EmailError(ExternalServiceError):
    pass


class ConfigurationError(AppException):
    """Configuração obrigatória ausente ou inválida."""
    status = 500


class GoogleLoginFailure(ExternalServiceError):
    """O Google (ou a rede até ele) recusou o login. `reason` não tem dado sensível: vai na URL de volta ao front."""

    def __init__(self, reason: str):
        super().__init__(f"Google recusou o login: {reason}")
        self.reason = reason


class AiError(ExternalServiceError):
    """A IA falhou ou respondeu vazio."""
