"""BCrypt (custo 12): só o hash. Roda em thread, porque gasta ~250 ms de CPU."""

from __future__ import annotations

import asyncio

import bcrypt

import exceptions as ex
from logs import log as _log

log = _log.getChild("auth.hasher")

MAX_PASSWORD_BYTES = 72  # limite do BCrypt


class BcryptPasswordHasher:
    ROUNDS = 12

    def hash_sync(self, password: str) -> str:
        if not password:
            log.warning("Tentativa de gerar hash de senha vazia")
            raise ex.Invalid("A senha é obrigatória.")
        raw = password.encode("utf-8")
        if len(raw) > MAX_PASSWORD_BYTES:
            log.warning("Senha acima de %d bytes recusada", MAX_PASSWORD_BYTES)
            raise ex.Invalid(f"A senha é longa demais (máximo de {MAX_PASSWORD_BYTES} bytes).")
        try:
            return bcrypt.hashpw(raw, bcrypt.gensalt(self.ROUNDS)).decode()
        except Exception as e:  # noqa: BLE001
            log.error("Falha ao gerar o hash BCrypt: %r", e)
            raise ex.AppException("Não foi possível proteger a senha.") from e

    def matches_sync(self, password: str | None, hashed: str | None) -> bool:
        if password is None or hashed is None:
            return False
        try:
            return bcrypt.checkpw(password.encode("utf-8"), hashed.encode())
        except ValueError:
            log.warning("Hash BCrypt malformado ou senha inválida na conferência")
            return False

    async def hash(self, password: str) -> str:
        return await asyncio.to_thread(self.hash_sync, password)

    async def matches(self, password: str | None, hashed: str | None) -> bool:
        return await asyncio.to_thread(self.matches_sync, password, hashed)
