"""Gerador de sessões: o `session make` do SQLAlchemy."""

from __future__ import annotations

from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from logs import log as _log

log = _log.getChild("database.session")


def make_session(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Fábrica de sessões ligada à engine. `expire_on_commit=False` mantém os objetos legíveis depois do commit,
    o que o modo assíncrono exige (não há carga preguiçosa fora do await)."""
    log.debug("Fábrica de sessões criada")
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False, autoflush=False)
