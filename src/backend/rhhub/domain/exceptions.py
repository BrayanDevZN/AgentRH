"""Erros de negócio. A camada de apresentação traduz cada subtipo para um código HTTP."""


class DomainException(Exception):
    status = 500

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class Invalid(DomainException):
    status = 400


class Unauthorized(DomainException):
    status = 401


class Forbidden(DomainException):
    status = 403


class NotFound(DomainException):
    status = 404


class Conflict(DomainException):
    status = 409


class Unprocessable(DomainException):
    status = 422


class TooManyRequests(DomainException):
    status = 429
