"""Banco de dados: `Base` (declarativa), models, conexão, migração, operações e o `DatabaseManager` que junta tudo."""

from .base import Base
from .manage import DatabaseManager

__all__ = ["Base", "DatabaseManager"]
