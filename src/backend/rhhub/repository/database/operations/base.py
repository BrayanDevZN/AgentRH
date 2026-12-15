"""Classe base das operações: recebe o `async_sessionmaker` e abre cada operação com `session.begin()`.

    class UserOperations(BaseOperations):
        entity = "Usuário"

        @operation()
        async def find_by_id(self, id_):
            async with self.begin() as session:
                ...

`begin()` é `sessions()` + `session.begin()`: commit ao sair, rollback se der erro. Erros do banco viram erros de
negócio: chave estrangeira inexistente em NotFound, violação de unicidade em Conflict e qualquer outra falha em
ServiceUnavailable.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import delete
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import exceptions as ex
from logs import log as _log

SessionMaker = async_sessionmaker[AsyncSession]


class BaseOperations:
    entity = "Registro"
    not_found_message = "Registro não encontrado"
    fk_message = "Registro relacionado não encontrado"
    conflict_default = "Registro já existe"

    def __init__(self, sessions: SessionMaker):
        if sessions is None or not callable(sessions):
            _log.getChild("operations").critical("%s criada sem session maker", type(self).__name__)
            raise ex.ConfigurationError(f"{type(self).__name__} precisa de um async_sessionmaker")
        self.sessions = sessions
        self.log = _log.getChild(f"operations.{type(self).__name__}")

    def conflict_message(self, detail: str) -> str:
        """Mensagem de Conflict a partir do detalhe do banco (em minúsculas). Cada operação refina o seu."""
        return self.conflict_default

    @asynccontextmanager
    async def begin(self) -> AsyncIterator[AsyncSession]:
        """Sessão nova + transação (`session.begin()`), traduzindo os erros do banco."""
        try:
            async with self.sessions() as session:
                async with session.begin():
                    yield session
        except IntegrityError as e:
            detail = str(e.orig).lower()
            if "foreign key" in detail:
                self.log.warning("Referência inexistente em %s: %s", self.entity, detail)
                raise ex.NotFound(self.fk_message) from e
            self.log.warning("Violação de unicidade ou regra em %s: %s", self.entity, detail)
            raise ex.Conflict(self.conflict_message(detail)) from e
        except SQLAlchemyError as e:
            self.log.error("Falha no banco em %s: %r", self.entity, e)
            raise ex.ServiceUnavailable("Banco de dados indisponível ou com erro") from e

    async def _save(self, session: AsyncSession, instance, model):
        """Insere (sem id) ou atualiza (com id; NotFound se não existe) e devolve a instância."""
        if instance.id is None:
            session.add(instance)
            await session.flush()
            self.log.info("%s criado(a): id=%s", self.entity, instance.id)
            return instance
        if await session.get(model, instance.id) is None:
            self.log.warning("%s id=%s não existe: nada a atualizar", self.entity, instance.id)
            raise ex.NotFound(self.not_found_message)
        merged = await session.merge(instance)
        await session.flush()
        self.log.info("%s atualizado(a): id=%s", self.entity, merged.id)
        return merged

    async def _delete_by_id(self, model, id_: int) -> bool:
        """Apaga pelo id. Levanta NotFound se não existe."""
        async with self.begin() as session:
            result = await session.execute(delete(model).where(model.id == id_))
        if result.rowcount == 0:
            self.log.warning("%s id=%s não existe: nada apagado", self.entity, id_)
            raise ex.NotFound(self.not_found_message)
        self.log.info("%s apagado(a): id=%s", self.entity, id_)
        return True
