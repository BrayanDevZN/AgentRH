"""DATABASE_URL já interpretada, para PostgreSQL (asyncpg) ou SQLite (aiosqlite): os dois são assíncronos.

A URL é opcional: vazia, ausente ou "none" vira SQLite local, no arquivo de `sqlite_path`.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import unquote, urlsplit

import exceptions as ex
from logs import log as _log

log = _log.getChild("database.url")


@dataclass(frozen=True)
class DatabaseUrl:
    kind: str  # "postgresql" | "sqlite"
    host: str | None = None
    port: int = 0
    database: str | None = None
    user: str | None = None
    password: str | None = None
    ssl: bool = False
    sqlite_file: str | None = None

    @property
    def is_postgres(self) -> bool:
        return self.kind == "postgresql"

    @staticmethod
    def is_none(raw: str | None) -> bool:
        return raw is None or raw.strip() == "" or raw.strip().lower() in ("none", "null")

    @staticmethod
    def parse(raw: str | None, sqlite_path: str = "./data/rhhub.db") -> "DatabaseUrl":
        if DatabaseUrl.is_none(raw):
            url = DatabaseUrl("sqlite", sqlite_file=os.path.abspath(sqlite_path))
            log.info("DATABASE_URL não definida: usando %s", url.describe())
            return url
        value = raw.strip()
        if "://" not in value:
            log.critical("DATABASE_URL sem esquema")
            raise ex.ConfigurationError("DATABASE_URL inválida: esperado postgresql://usuario:senha@host:porta/banco")
        scheme, rest = value.split("://", 1)
        if "postgres" not in scheme.lower():
            log.critical("DATABASE_URL com banco não suportado: %s", scheme.split(":")[0])
            raise ex.ConfigurationError(f"DATABASE_URL com banco não suportado: {scheme.split(':')[0]} "
                                        "(use postgresql:// ou deixe none para SQLite)")
        parts = urlsplit("postgresql://" + rest)
        database = parts.path.lstrip("/")
        if not parts.hostname or not database:
            log.critical("DATABASE_URL sem host ou nome do banco")
            raise ex.ConfigurationError("DATABASE_URL precisa de host e nome do banco")
        query = (parts.query or "").lower()
        ssl = "sslmode=require" in query or "sslmode=verify" in query or "ssl=true" in query
        url = DatabaseUrl("postgresql", parts.hostname, parts.port or 5432, database,
                          unquote(parts.username) if parts.username else None,
                          unquote(parts.password) if parts.password else None, ssl)
        log.info("DATABASE_URL lida: %s", url.describe())
        return url

    def sqlalchemy_url(self) -> str:
        """URL do driver assíncrono: postgresql+asyncpg ou sqlite+aiosqlite."""
        if self.kind == "sqlite":
            return f"sqlite+aiosqlite:///{self.sqlite_file}"
        from sqlalchemy.engine import URL

        return URL.create("postgresql+asyncpg", self.user, self.password, self.host, self.port,
                          self.database).render_as_string(hide_password=False)

    def describe(self) -> str:
        """Texto seguro para log (sem usuário nem senha)."""
        if self.kind == "postgresql":
            return f"PostgreSQL {self.host}:{self.port}/{self.database}"
        return f"SQLite {self.sqlite_file}"
