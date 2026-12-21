"""O banco local (SQLite), usado quando não há DATABASE_URL."""

from __future__ import annotations

import os

SQLITE_PATH = "./data/rhhub.db"  # caminho fixo, sem opção de configurar


def sqlite_url() -> str:
    return f"sqlite+aiosqlite:///{os.path.abspath(SQLITE_PATH)}"
