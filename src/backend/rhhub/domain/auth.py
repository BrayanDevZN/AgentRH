"""JWT de sessão (HS256), política de acesso e códigos de verificação."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

from rhhub.domain import exceptions as ex
from rhhub.domain.models import Role, User


class TokenType(Enum):
    """Os três JWT de sessão: cada um tem cookie, duração e uso próprios."""

    ACCESS = ("access", "X-user_token", timedelta(minutes=15))
    REFRESH = ("refresh", "X-user_refresh_token", timedelta(days=7))
    TWO_FACTOR = ("2fa", "X-auth2_token", timedelta(minutes=5))

    def __init__(self, claim: str, cookie: str, lifetime: timedelta):
        self.claim = claim
        self.cookie = cookie
        self.lifetime = lifetime

    @staticmethod
    def from_claim(value: str):
        for t in TokenType:
            if t.claim == value:
                return t
        return None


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


@dataclass(frozen=True)
class TokenClaims:
    subject: uuid.UUID
    type: TokenType
    id: str
    issued_at: datetime
    expires_at: datetime


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


MIN_SECRET_LENGTH = 32


class JwtService:
    """Só aceita HS256, confere a assinatura em tempo constante, a expiração e o tipo esperado."""

    def __init__(self, secret: str):
        if secret is None or len(secret.strip()) < MIN_SECRET_LENGTH:
            raise ValueError(f"JWT_SECRET precisa ter pelo menos {MIN_SECRET_LENGTH} caracteres")
        self._secret = secret.strip().encode()

    def issue(self, subject: uuid.UUID, type_: TokenType, now: datetime, token_id: str | None = None) -> str:
        header = {"alg": "HS256", "typ": "JWT"}
        claims = {"sub": str(subject), "typ": type_.claim, "jti": token_id or str(uuid.uuid4()),
                  "iat": int(now.timestamp()), "exp": int((now + type_.lifetime).timestamp())}
        signing = _b64(json.dumps(header, separators=(",", ":")).encode()) + "." \
            + _b64(json.dumps(claims, separators=(",", ":")).encode())
        return signing + "." + _b64(self._hmac(signing))

    def verify(self, token: str | None, expected: TokenType, now: datetime) -> TokenClaims:
        if token is None or not token.strip():
            raise _invalid()
        parts = token.strip().split(".")
        if len(parts) != 3:
            raise _invalid()
        try:
            header = json.loads(_unb64(parts[0]))
            if header.get("alg") != "HS256":
                raise _invalid()
            if not hmac.compare_digest(_unb64(parts[2]), self._hmac(parts[0] + "." + parts[1])):
                raise _invalid()
            body = json.loads(_unb64(parts[1]))
            type_ = TokenType.from_claim(str(body.get("typ", "")))
            if type_ != expected:
                raise _invalid()
            expires = datetime.fromtimestamp(int(body.get("exp", 0)), tz=now.tzinfo)
            if expires <= now:
                raise ex.Unauthorized("Sessão expirada.")
            return TokenClaims(uuid.UUID(str(body["sub"])), type_, str(body.get("jti", "")),
                               datetime.fromtimestamp(int(body.get("iat", 0)), tz=now.tzinfo), expires)
        except ex.DomainException:
            raise
        except (ValueError, KeyError, TypeError, AttributeError):
            raise _invalid() from None

    def _hmac(self, data: str) -> bytes:
        return hmac.new(self._secret, data.encode(), hashlib.sha256).digest()


def _invalid() -> ex.Unauthorized:
    return ex.Unauthorized("Token inválido.")


class AccessPolicy:
    """Quem pode o quê. O admin raiz é o admin cujo e-mail é o ADMIN_EMAIL."""

    def __init__(self, root_email: str | None):
        self.root_email = (root_email or "").strip().lower()

    def is_root(self, user: User) -> bool:
        return user.is_admin and bool(self.root_email) and self.root_email == user.email

    def require_admin(self, actor: User) -> None:
        if not actor.is_admin:
            raise ex.Forbidden("Apenas administradores podem fazer isso.")

    def require_root(self, actor: User) -> None:
        if not self.is_root(actor):
            raise ex.Forbidden("Apenas o administrador raiz pode fazer isso.")

    def check_promote(self, actor: User, target: User) -> None:
        self.require_admin(actor)
        if target.is_admin:
            raise ex.Conflict("Esse usuário já é administrador.")

    def check_demote(self, actor: User, target: User) -> None:
        self.require_root(actor)
        if not target.is_admin or self.is_root(target):
            raise ex.Forbidden("Não é possível rebaixar esse usuário.")

    def check_delete(self, actor: User, target: User) -> None:
        if self.is_root(target):
            raise ex.Forbidden("A conta do administrador raiz não pode ser excluída.")
        if actor.id is not None and actor.id == target.id:
            return
        self.require_root(actor)


ADMIN = Role.ADMIN
