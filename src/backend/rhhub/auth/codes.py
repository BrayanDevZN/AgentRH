"""Códigos de verificação enviados por e-mail (cadastro, 2FA e recuperação de senha)."""

from __future__ import annotations

import secrets
from enum import Enum
from datetime import timedelta


class CodePurpose(Enum):
    """Para que serve um código: define o prefixo da chave no Redis e a validade."""

    SIGNUP = ("email_sender:create:", timedelta(minutes=15))
    TWO_FACTOR = ("email_sender:auth:", timedelta(minutes=5))
    PASSWORD_RESET = ("user_sender:update:", timedelta(minutes=8))

    def __init__(self, prefix: str, valid_for: timedelta):
        self.prefix = prefix
        self.valid_for = valid_for

    def key(self, email: str) -> str:
        return self.prefix + email


def six_digits() -> str:
    return f"{secrets.randbelow(1_000_000):06d}"
