"""JWT de sessão (HS256): emissão e verificação. Só aceita HS256, confere a assinatura em tempo constante, a
expiração e o tipo esperado."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum

import exceptions as ex
from logs import log as _log

log = _log.getChild("auth.tokens")

MIN_SECRET_LENGTH = 32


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


def _invalid(why: str) -> ex.Unauthorized:
    """O motivo vai só para o log; quem chama recebe sempre a mesma mensagem, sem pistas."""
    log.warning("Token recusado: %s", why)
    return ex.Unauthorized("Token inválido.")


class JwtService:
    def __init__(self, secret: str):
        if secret is None or len(secret.strip()) < MIN_SECRET_LENGTH:
            log.critical("JWT_SECRET ausente ou com menos de %d caracteres", MIN_SECRET_LENGTH)
            raise ex.ConfigurationError(f"JWT_SECRET precisa ter pelo menos {MIN_SECRET_LENGTH} caracteres")
        self._secret = secret.strip().encode()

    def issue(self, subject: uuid.UUID, type_: TokenType, now: datetime, token_id: str | None = None) -> str:
        header = {"alg": "HS256", "typ": "JWT"}
        claims = {"sub": str(subject), "typ": type_.claim, "jti": token_id or str(uuid.uuid4()),
                  "iat": int(now.timestamp()), "exp": int((now + type_.lifetime).timestamp())}
        signing = _b64(json.dumps(header, separators=(",", ":")).encode()) + "." \
            + _b64(json.dumps(claims, separators=(",", ":")).encode())
        log.debug("Token %s emitido para %s", type_.claim, subject)
        return signing + "." + _b64(self._hmac(signing))

    def verify(self, token: str | None, expected: TokenType, now: datetime) -> TokenClaims:
        if token is None or not token.strip():
            raise _invalid("token ausente")
        parts = token.strip().split(".")
        if len(parts) != 3:
            raise _invalid("formato inesperado")
        try:
            header = json.loads(_unb64(parts[0]))
            if header.get("alg") != "HS256":
                raise _invalid(f"algoritmo {header.get('alg')!r} não aceito")
            if not hmac.compare_digest(_unb64(parts[2]), self._hmac(parts[0] + "." + parts[1])):
                raise _invalid("assinatura não confere")
            body = json.loads(_unb64(parts[1]))
            type_ = TokenType.from_claim(str(body.get("typ", "")))
            if type_ != expected:
                raise _invalid(f"tipo {body.get('typ')!r}, esperado {expected.claim!r}")
            expires = datetime.fromtimestamp(int(body.get("exp", 0)), tz=now.tzinfo)
            if expires <= now:
                log.info("Token %s expirado", expected.claim)
                raise ex.Unauthorized("Sessão expirada.")
            return TokenClaims(uuid.UUID(str(body["sub"])), type_, str(body.get("jti", "")),
                               datetime.fromtimestamp(int(body.get("iat", 0)), tz=now.tzinfo), expires)
        except ex.AppException:
            raise
        except (ValueError, KeyError, TypeError, AttributeError) as e:
            raise _invalid(f"conteúdo ilegível ({type(e).__name__})") from None

    def _hmac(self, data: str) -> bytes:
        return hmac.new(self._secret, data.encode(), hashlib.sha256).digest()
