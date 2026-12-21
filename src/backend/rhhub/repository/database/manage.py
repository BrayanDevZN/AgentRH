"""Junta tudo de database: URL, conexão, migração e operações.

    db = DatabaseManager.from_settings(settings)
    await db.start()                                   # testa a conexão e prepara as tabelas
    user = await db.operations.user_operations.find_by_email("a@b.com")
    await db.close()
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

import exceptions as ex
from config.settings import Settings
from logs import log as _log

from .connection import ConnectionManager
from .migrate import Migrator
from .operations import OperationsManager
from .url import sqlite_url

log = _log.getChild("database.manage")


class DatabaseManager:
    def __init__(self, url: str | None = None, pool_size: int = 10):
        """`url` pronta (postgresql+asyncpg://...); None: SQLite local."""
        if url is None:
            log.info("DATABASE_URL não definida: usando o SQLite local")
        self.url = url  # a que foi recebida (None: não há outro banco além do local)
        self.connection = ConnectionManager(url or sqlite_url(), pool_size)
        self.migrator = Migrator(self.connection.engine)
        self.operations = OperationsManager(self.connection.sessions)

    @staticmethod
    def from_settings(settings: Settings) -> "DatabaseManager":
        return DatabaseManager(settings.database_url, settings.pool_size)

    @property
    def sessions(self):
        """O `async_sessionmaker`, para quem precisar abrir sessões por conta própria."""
        return self.connection.sessions

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.connection.session() as session:
            yield session

    async def start(self, add_missing_columns: bool = True) -> None:
        """Testa a conexão, cria as tabelas que faltam e (por padrão) acrescenta as colunas novas dos models."""
        log.info("Iniciando o banco: %s", self.connection.description)
        await self.connection.test()
        await self.migrator.create_tables()
        if add_missing_columns:
            await self.migrator.add_missing_columns()
        log.info("Banco pronto: %s", self.connection.description)

    async def make_migrate(self) -> dict[str, int]:
        """Cria as tabelas e, se houver DATABASE_URL e também um banco local, copia os dados do local para o banco da
        URL. Devolve as linhas copiadas por tabela (vazio quando não há o que copiar)."""
        migrator = Migrator(self.connection.engine)
        await migrator.create_tables()
        local_url = migrator.get_local()
        if local_url is None or self.url is None:
            log.info("Migração: nada a copiar")
            return {}
        local = create_async_engine(local_url)
        try:
            return await Migrator(local).copy(migrator.engine)  # origem: o local; destino: o da URL
        except ex.Conflict as e:
            log.warning("Migração: cópia não feita: %s", e.message)
            return {}
        finally:
            await local.dispose()

    async def test(self) -> None:
        await self.connection.test()

    async def close(self) -> None:
        await self.connection.dispose()
