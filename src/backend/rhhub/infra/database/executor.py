"""Executor de SQL assíncrono com parâmetros nomeados (`:nome`) para PostgreSQL e SQLite.

Os repositórios escrevem um SQL só. Aqui os valores são convertidos para o que cada banco guarda (UUID e data em
texto no SQLite) e as linhas voltam em `Row`, que lê os tipos dos dois jeitos.
"""

from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import event, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

from rhhub.infra.database.url import DatabaseUrl

log = logging.getLogger(__name__)


class ConstraintViolation(Exception):
    """Violação de unicidade, chave estrangeira ou CHECK. detail diz qual (para traduzir em erro de negócio)."""

    def __init__(self, detail: str):
        super().__init__(detail)
        self.detail = detail


class Row:
    """Uma linha do resultado, com leitura tolerante aos dois bancos."""

    def __init__(self, mapping: dict[str, Any]):
        self._d = {k.lower(): v for k, v in mapping.items()}

    def raw(self, column: str):
        return self._d.get(column.lower())

    def string(self, column: str) -> str | None:
        v = self.raw(column)
        return None if v is None else str(v)

    def long(self, column: str) -> int | None:
        v = self.raw(column)
        return None if v is None else int(v)

    integer = long

    def bool(self, column: str) -> bool:
        v = self.raw(column)
        return bool(v) if v is not None else False

    def uuid(self, column: str) -> uuid.UUID | None:
        v = self.raw(column)
        if v is None:
            return None
        return v if isinstance(v, uuid.UUID) else uuid.UUID(str(v))

    def instant(self, column: str) -> datetime | None:
        v = self.raw(column)
        if v is None:
            return None
        if isinstance(v, datetime):
            return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
        parsed = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)

    def bytes(self, column: str) -> bytes | None:
        v = self.raw(column)
        if v is None:
            return None
        return bytes(v)


class SqlExecutor:
    def __init__(self, url: DatabaseUrl, pool_size: int = 10):
        self.url = url
        self.postgres = url.is_postgres
        if url.is_postgres:
            connect_args: dict[str, Any] = {}
            if url.ssl:
                connect_args["ssl"] = True
            self.engine: AsyncEngine = create_async_engine(
                url.sqlalchemy_url(), pool_size=pool_size, max_overflow=pool_size, pool_pre_ping=True,
                connect_args=connect_args)
        else:
            os.makedirs(os.path.dirname(url.sqlite_file) or ".", exist_ok=True)
            self.engine = create_async_engine(url.sqlalchemy_url(), poolclass=NullPool)

            @event.listens_for(self.engine.sync_engine, "connect")
            def _pragma(dbapi_connection, _record):  # pragma: no cover - ligado pelo driver
                cursor = dbapi_connection.cursor()
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()

    # ---- conversão ----
    def _param(self, value: Any) -> Any:
        if self.postgres:
            return value
        if isinstance(value, uuid.UUID):
            return str(value)
        if isinstance(value, datetime):
            return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") \
                + f"{value.microsecond // 1000:03d}Z"
        return value

    def _params(self, params: dict[str, Any] | None) -> dict[str, Any]:
        return {k: self._param(v) for k, v in (params or {}).items()}

    # ---- execução ----
    async def query(self, sql: str, params: dict[str, Any] | None = None) -> list[Row]:
        try:
            async with self.engine.begin() as conn:
                result = await conn.execute(text(sql), self._params(params))
                if not result.returns_rows:
                    return []
                return [Row(dict(r._mapping)) for r in result.fetchall()]
        except IntegrityError as e:
            raise ConstraintViolation(str(e.orig)) from e

    async def one(self, sql: str, params: dict[str, Any] | None = None) -> Row | None:
        rows = await self.query(sql, params)
        return rows[0] if rows else None

    async def update(self, sql: str, params: dict[str, Any] | None = None) -> int:
        try:
            async with self.engine.begin() as conn:
                result = await conn.execute(text(sql), self._params(params))
                return result.rowcount
        except IntegrityError as e:
            raise ConstraintViolation(str(e.orig)) from e

    async def dispose(self) -> None:
        await self.engine.dispose()
