"""Cache-aside no Redis. O cache é só um atalho: nunca derruba nem atrasa a aplicação.

Toda falha do Redis (erro ou mais de 300 ms) vira "não achei" e a leitura segue pelo banco; depois de uma falha o
cache fica desligado por 30 s. O TTL curto limita o estrago se uma invalidação falhar. Valor vazio (não encontrado)
não é guardado.
"""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import time
import uuid
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Awaitable, Callable

from rhhub.domain.models import Notification, User, Vacancy
from rhhub.infra.redis.store import RedisStore

log = logging.getLogger(__name__)

OP_TIMEOUT = 0.3
PAUSE_SECONDS = 30.0

# Prazos e chaves (tudo começa com "cache:")
LONG = timedelta(minutes=5)
SHORT = timedelta(seconds=60)
VACANCY_PREFIX = "cache:vacancy:"
VACANCY_ALL = VACANCY_PREFIX + "all"


def user_identity_key(public_id: uuid.UUID) -> str:
    return f"cache:user:identity:{public_id}"


def vacancy_key(id_: int) -> str:
    return f"{VACANCY_PREFIX}id:{id_}"


def notification_prefix(user_id: int) -> str:
    return f"cache:notif:{user_id}:"


def notification_list_key(user_id: int, limit: int) -> str:
    return f"{notification_prefix(user_id)}list:{limit}"


def notification_unread_key(user_id: int) -> str:
    return f"{notification_prefix(user_id)}unread"


# ---- (de)serialização dos modelos que vão para o cache ----
def _default(value: Any):
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, uuid.UUID):
        return str(value)
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, tuple):
        return list(value)
    raise TypeError(type(value).__name__)


def encode(value: Any) -> str:
    def prepare(v):
        if dataclasses.is_dataclass(v):
            return {f.name: prepare(getattr(v, f.name)) for f in dataclasses.fields(v)}
        if isinstance(v, (list, tuple)):
            return [prepare(i) for i in v]
        return v

    return json.dumps(prepare(value), default=_default)


def _dt(v):
    return datetime.fromisoformat(v) if v else None


def decode_user(d: dict) -> User:
    from rhhub.domain.models import AuthProvider, Gender, Role

    return User(d["id"], uuid.UUID(d["public_id"]), d["name"], d["email"], d["cpf"], d["age"],
                Gender(d["gender"]) if d["gender"] else None, d["password_hash"], d["two_factor"], Role(d["role"]),
                AuthProvider(d["provider"]), d["google_sub"], _dt(d["created_at"]))


def decode_vacancy(d: dict) -> Vacancy:
    return Vacancy(d["id"], d["name"], d["description"], d["requirements"], d["responsibilities"], d["created_by"],
                   _dt(d["created_at"]), d["has_photo"], tuple(d["stages"]), _dt(d["expires_at"]), d["applicants"],
                   d.get("company_id"), d.get("company_name"))


def decode_notification(d: dict) -> Notification:
    return Notification(d["id"], d["user_id"], d["title"], d["message"], d["link"], d["read"], _dt(d["created_at"]))


class QueryCache:
    def __init__(self, redis: RedisStore | None):
        self.redis = redis
        self._paused_until = 0.0

    def _paused(self) -> bool:
        return time.monotonic() < self._paused_until

    def _trip(self, what: str, error: BaseException) -> None:
        if not self._paused():
            log.warning("Cache indisponível (%s): %r. Seguindo sem cache por %d s", what, error, PAUSE_SECONDS)
        self._paused_until = time.monotonic() + PAUSE_SECONDS

    async def _read(self, key: str) -> tuple[bool, Any]:
        if self.redis is None or self._paused():
            return False, None
        try:
            text = await asyncio.wait_for(self.redis.get(key), OP_TIMEOUT)
        except Exception as e:  # noqa: BLE001 - qualquer falha do Redis vira "não achei"
            self._trip(f"ler {key}", e)
            return False, None
        if text is None:
            return False, None
        try:
            return True, json.loads(text)
        except ValueError:
            log.warning("Cache %s: valor ilegível, ignorado", key)
            try:
                await self.redis.delete(key)
            except Exception:  # noqa: BLE001
                pass
            return False, None

    async def _write(self, key: str, value: Any, ttl: timedelta) -> None:
        if self.redis is None or self._paused():
            return
        try:
            await asyncio.wait_for(self.redis.set(key, encode(value), ttl), OP_TIMEOUT)
        except Exception as e:  # noqa: BLE001
            self._trip(f"gravar {key}", e)

    async def one(self, key: str, ttl: timedelta, decode: Callable[[Any], Any],
                  loader: Callable[[], Awaitable[Any]]) -> Any:
        hit, data = await self._read(key)
        if hit:
            try:
                return decode(data)
            except (KeyError, TypeError, ValueError):
                log.warning("Cache %s: formato antigo, ignorado", key)
        value = await loader()
        if value is not None:
            await self._write(key, value, ttl)
        return value

    async def list(self, key: str, ttl: timedelta, decode: Callable[[Any], Any],
                   loader: Callable[[], Awaitable[list]]) -> list:
        hit, data = await self._read(key)
        if hit:
            try:
                return [decode(i) for i in data]
            except (KeyError, TypeError, ValueError):
                log.warning("Cache %s: formato antigo, ignorado", key)
        values = await loader()
        await self._write(key, values, ttl)  # lista vazia também é um resultado válido
        return values

    async def evict(self, *keys: str) -> None:
        """A invalidação não respeita a pausa: apagar é o que evita dado velho, então sempre tenta."""
        if self.redis is None:
            return
        try:
            await asyncio.wait_for(self.redis.delete(*keys), OP_TIMEOUT)
        except Exception as e:  # noqa: BLE001
            self._trip("apagar " + ",".join(keys), e)

    async def evict_prefix(self, prefix: str) -> None:
        if self.redis is None:
            return
        try:
            await asyncio.wait_for(self.redis.delete_by_prefix(prefix), OP_TIMEOUT * 10)
        except Exception as e:  # noqa: BLE001
            self._trip("apagar o prefixo " + prefix, e)
