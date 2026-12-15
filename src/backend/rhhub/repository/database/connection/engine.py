"""Criação da engine assíncrona e teste da conexão. Recebe a URL do driver já pronta (postgresql+asyncpg ou
sqlite+aiosqlite); quem interpreta a DATABASE_URL é o url.py."""

from __future__ import annotations

import os

from sqlalchemy import event, text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.pool import NullPool

import exceptions as ex
from logs import log as _log

log = _log.getChild("database.engine")


class DatabaseEngine:
    def __init__(self, url: str, pool_size: int = 10, ssl: bool = False):
        try:
            parsed = make_url(url)
        except Exception as e:  # noqa: BLE001
            log.critical("URL do banco ilegível: %r", e)
            raise ex.ConfigurationError("URL do banco inválida") from e
        self.postgres = parsed.get_backend_name() == "postgresql"
        self.sqlite = parsed.get_backend_name() == "sqlite"
        if not (self.postgres or self.sqlite):
            log.critical("Banco não suportado: %s", parsed.get_backend_name())
            raise ex.ConfigurationError(f"Banco não suportado: {parsed.get_backend_name()}")
        if not parsed.get_driver_name() in ("asyncpg", "aiosqlite"):
            log.critical("Driver não assíncrono: %s", parsed.drivername)
            raise ex.ConfigurationError(f"O driver {parsed.drivername} não é assíncrono "
                                        "(use postgresql+asyncpg ou sqlite+aiosqlite)")
        self.description = (f"PostgreSQL {parsed.host}:{parsed.port or 5432}/{parsed.database}" if self.postgres
                            else f"SQLite {parsed.database}")
        self.engine: AsyncEngine = self._create(url, parsed.database, pool_size, ssl)

    def _create(self, url: str, sqlite_file: str | None, pool_size: int, ssl: bool) -> AsyncEngine:
        try:
            if self.postgres:
                engine = create_async_engine(url, pool_size=pool_size, max_overflow=pool_size, pool_pre_ping=True,
                                             connect_args={"ssl": True} if ssl else {})
            else:
                if sqlite_file:
                    os.makedirs(os.path.dirname(os.path.abspath(sqlite_file)) or ".", exist_ok=True)
                engine = create_async_engine(url, poolclass=NullPool)

                @event.listens_for(engine.sync_engine, "connect")
                def _pragma(dbapi_connection, _record):  # liga as chaves estrangeiras, que o SQLite ignora por padrão
                    cursor = dbapi_connection.cursor()
                    cursor.execute("PRAGMA foreign_keys=ON")
                    cursor.close()
        except ex.AppException:
            raise
        except Exception as e:  # noqa: BLE001 - driver ausente (asyncpg, aiosqlite), argumento inválido
            log.critical("Não foi possível criar a engine de %s: %r", self.description, e)
            raise ex.ConfigurationError(f"Não foi possível criar a conexão com o banco: {e}") from e
        log.info("Engine criada: %s", self.description)
        return engine

    async def test(self) -> None:
        """Abre uma conexão e executa SELECT 1. Levanta ServiceUnavailable se o banco não responde."""
        try:
            async with self.engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
        except Exception as e:  # noqa: BLE001 - rede, credencial, banco fora do ar
            log.error("Banco inacessível (%s): %r", self.description, e)
            raise ex.ServiceUnavailable("Banco de dados indisponível") from e
        log.info("Conexão com %s ok", self.description)

    async def dispose(self) -> None:
        await self.engine.dispose()
        log.info("Conexões com %s encerradas", self.description)
