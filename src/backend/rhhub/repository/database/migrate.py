"""Operações de esquema: criar, listar, completar e apagar tabelas a partir dos models.

    migrator = Migrator(manager.engine)
    await migrator.create_tables()      # só cria o que falta
    await migrator.add_missing_columns()  # acrescenta colunas novas dos models em tabelas já existentes
"""

from __future__ import annotations

from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.schema import CreateColumn

import exceptions as ex
from logs import log as _log

from .base import Base

log = _log.getChild("database.migrate")


def _register_models() -> None:
    from . import models  # noqa: F401 - registra todos os models em Base.metadata


class Migrator:
    def __init__(self, engine: AsyncEngine):
        self.engine = engine

    @staticmethod
    def model_tables() -> list[str]:
        """Tabelas dos models, na ordem das chaves estrangeiras."""
        _register_models()
        return [t.name for t in Base.metadata.sorted_tables]

    async def existing_tables(self) -> list[str]:
        """Tabelas que já existem no banco."""
        try:
            async with self.engine.connect() as conn:
                return sorted(await conn.run_sync(lambda c: inspect(c).get_table_names()))
        except SQLAlchemyError as e:
            log.error("Falha ao listar as tabelas: %r", e)
            raise ex.ServiceUnavailable("Não foi possível ler o esquema do banco") from e

    async def missing_tables(self) -> list[str]:
        existing = set(await self.existing_tables())
        return [name for name in self.model_tables() if name not in existing]

    async def create_tables(self) -> list[str]:
        """Cria as tabelas que faltam (as existentes ficam como estão). Devolve os nomes das criadas."""
        missing = await self.missing_tables()
        try:
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        except SQLAlchemyError as e:
            log.error("Falha ao criar as tabelas: %r", e)
            raise ex.ServiceUnavailable("Não foi possível criar as tabelas do banco") from e
        if missing:
            log.info("Tabelas criadas: %s", ", ".join(missing))
        else:
            log.info("Tabelas já existem: nada a criar")
        return missing

    async def missing_columns(self) -> dict[str, list[str]]:
        """Colunas dos models que faltam nas tabelas existentes, por tabela."""
        _register_models()

        def collect(conn):
            inspector = inspect(conn)
            found: dict[str, list[str]] = {}
            for table in Base.metadata.sorted_tables:
                if not inspector.has_table(table.name):
                    continue
                have = {c["name"] for c in inspector.get_columns(table.name)}
                lacking = [c.name for c in table.columns if c.name not in have]
                if lacking:
                    found[table.name] = lacking
            return found

        try:
            async with self.engine.connect() as conn:
                return await conn.run_sync(collect)
        except SQLAlchemyError as e:
            log.error("Falha ao comparar as colunas: %r", e)
            raise ex.ServiceUnavailable("Não foi possível ler o esquema do banco") from e

    async def add_missing_columns(self) -> dict[str, list[str]]:
        """ALTER TABLE ADD COLUMN para cada coluna nova dos models. Coluna NOT NULL sem valor padrão não dá para
        acrescentar numa tabela com dados: levanta Conflict, e o ajuste precisa ser feito à mão. A chave estrangeira
        da coluna nova não é criada pelo ALTER. Devolve o que foi acrescentado."""
        lacking = await self.missing_columns()
        added: dict[str, list[str]] = {}
        for table_name, names in lacking.items():
            table = Base.metadata.tables[table_name]
            for name in names:
                column = table.columns[name]
                if not column.nullable and column.server_default is None and not column.primary_key:
                    log.error("A coluna %s.%s é NOT NULL sem valor padrão: não dá para acrescentar", table_name, name)
                    raise ex.Conflict(f"Não é possível acrescentar {table_name}.{name}: NOT NULL sem valor padrão")
                try:
                    async with self.engine.begin() as conn:
                        ddl = str(CreateColumn(column).compile(dialect=self.engine.dialect))
                        await conn.exec_driver_sql(f"ALTER TABLE {table_name} ADD COLUMN {ddl}")
                except SQLAlchemyError as e:
                    log.error("Falha ao acrescentar %s.%s: %r", table_name, name, e)
                    raise ex.ServiceUnavailable(f"Não foi possível acrescentar a coluna {table_name}.{name}") from e
                log.info("Coluna acrescentada: %s.%s", table_name, name)
                added.setdefault(table_name, []).append(name)
        if not added:
            log.info("Colunas em dia: nada a acrescentar")
        return added

    async def drop_tables(self, confirm: bool = False) -> None:
        """Apaga todas as tabelas dos models, com os dados. Só roda com confirm=True."""
        if not confirm:
            log.warning("drop_tables chamado sem confirmação: nada foi apagado")
            raise ex.Invalid("Apagar as tabelas exige confirm=True")
        _register_models()
        try:
            async with self.engine.begin() as conn:
                await conn.run_sync(Base.metadata.drop_all)
        except SQLAlchemyError as e:
            log.error("Falha ao apagar as tabelas: %r", e)
            raise ex.ServiceUnavailable("Não foi possível apagar as tabelas do banco") from e
        log.warning("Todas as tabelas foram apagadas")

    async def recreate_tables(self, confirm: bool = False) -> None:
        """Apaga e cria de novo (dados perdidos). Só roda com confirm=True."""
        await self.drop_tables(confirm)
        await self.create_tables()
