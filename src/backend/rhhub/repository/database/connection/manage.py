"""Junta a engine e a fábrica de sessões.

    manager = ConnectionManager(sqlalchemy_url, pool_size=10)
    await manager.test()
    async with manager.session() as session:     # commit ao sair, rollback se der erro
        session.add(...)
    await manager.dispose()
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession

from logs import log as _log

from .engine import DatabaseEngine
from .session import make_session

log = _log.getChild("database.manage")


class ConnectionManager:
    def __init__(self, url: str, pool_size: int = 10, ssl: bool = False):
        self._database = DatabaseEngine(url, pool_size, ssl)
        self.sessions = make_session(self._database.engine)

    @property
    def engine(self) -> AsyncEngine:
        return self._database.engine

    @property
    def description(self) -> str:
        return self._database.description

    @asynccontextmanager
    async def session(self) -> AsyncIterator[AsyncSession]:
        """Uma sessão por unidade de trabalho: commit ao sair; qualquer erro desfaz tudo e sobe."""
        async with self.sessions() as session:
            try:
                yield session
                await session.commit()
            except Exception:
                log.warning("Erro na sessão com %s: desfazendo a transação", self.description)
                await session.rollback()
                raise

    async def test(self) -> None:
        await self._database.test()

    async def dispose(self) -> None:
        await self._database.dispose()
