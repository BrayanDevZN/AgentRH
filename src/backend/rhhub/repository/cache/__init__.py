"""Redis: conexão (`RedisConnection`) e as operações que o sistema usa (`CacheManager`)."""

from .connect import RedisConnection
from .manage import CacheManager

__all__ = ["CacheManager", "RedisConnection"]
