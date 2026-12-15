"""Junta tudo de database: URL, conexão, migração e operações.

    db = DatabaseManager.from_settings(settings)
    await db.start()                                   # testa a conexão e prepara as tabelas
    user = await db.operations.user_operations.find_by_email("a@b.com")
    await db.close()
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncSession

from config.settings import Settings
from logs import log as _log

from .connection import ConnectionManager
from .migrate import Migrator
from .operations import OperationsManager
from .url import DatabaseUrl

log = _log.getChild("database.manage")


class DatabaseManager:
    def __init__(self, url: DatabaseUrl, pool_size: int = 10):
        self.url = url
        self.connection = ConnectionManager(url.sqlalchemy_url(), pool_size, url.ssl)
        self.migrator = Migrator(self.connection.engine)
        self.operations = OperationsManager(self.connection.sessions)

    @staticmethod
    def from_settings(settings: Settings) -> "DatabaseManager":
        """DATABASE_URL vazia ou none: SQLite em SQLITE_PATH; senão, PostgreSQL."""
        return DatabaseManager(DatabaseUrl.parse(settings.database_url, settings.sqlite_path), settings.pool_size)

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
        log.info("Iniciando o banco: %s", self.url.describe())
        await self.connection.test()
        await self.migrator.create_tables()
        if add_missing_columns:
            await self.migrator.add_missing_columns()
        log.info("Banco pronto: %s", self.url.describe())

    async def test(self) -> None:
        await self.connection.test()

    async def close(self) -> None:
        await self.connection.dispose()
