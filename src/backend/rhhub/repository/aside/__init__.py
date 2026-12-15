"""Cache-aside sobre as operações do banco: uma classe por tabela e o `AsideManager` que junta todas."""

from .base import BaseAside, PhotoAside
from .manage import AsideManager

__all__ = ["AsideManager", "BaseAside", "PhotoAside"]
