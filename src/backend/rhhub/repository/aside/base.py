"""Base do cache-aside: cada classe recebe o `CacheManager` (Redis) e a operação do banco da sua tabela.

- Criar: faz a operação e guarda o resultado no cache com prazo (TTL); as listas e consultas da tabela são apagadas.
- Ler: se há no cache, devolve; se não, faz a operação, guarda no cache e devolve. Resultado vazio (None) não é guardado.
- Atualizar e apagar: apaga o cache da tabela antes e depois da operação (o segundo apagão fecha a janela em que uma
  leitura concorrente repõe o dado velho), e faz a operação.

Todas as chaves começam em `cache:<tabela>:`; `id:` guarda um registro e `q:` guarda consultas e listas. O cache nunca
derruba a aplicação: se o Redis falha, a leitura segue pelo banco (ver CacheManager).
"""

from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable
from datetime import timedelta
from typing import Any

import exceptions as ex
from logs import log as _log

from ..cache import CacheManager
from .codec import decode, encode

LONG = timedelta(minutes=5)
SHORT = timedelta(seconds=60)
MAX_PHOTO_BYTES = 256 * 1024  # fotos maiores que isto não entram no cache


def digest(value: Any) -> str:
    """Resumo curto de um texto livre (e-mail, busca), para a chave não carregar dado pessoal nem ficar enorme."""
    return hashlib.sha1(str(value).strip().lower().encode()).hexdigest()[:16]


class BaseAside:
    table = ""  # nome da tabela nas chaves
    model = None  # model do ORM guardado
    ttl = LONG
    exclude: tuple[str, ...] = ()  # colunas que nunca vão para o cache

    def __init__(self, cache: CacheManager, operations):
        if cache is None or operations is None:
            _log.getChild("aside").critical("%s criada sem cache ou sem operações", type(self).__name__)
            raise ex.ConfigurationError(f"{type(self).__name__} precisa do CacheManager e das operações do banco")
        self.cache, self.ops = cache, operations
        self.log = _log.getChild(f"aside.{type(self).__name__}")

    # ---------------------------------------------------------------- chaves
    @property
    def prefix(self) -> str:
        return f"cache:{self.table}:"

    def key(self, *parts: Any) -> str:
        return self.prefix + ":".join(str(p) for p in parts)

    def id_key(self, id_: Any) -> str:
        return self.key("id", id_)

    def query_key(self, *parts: Any) -> str:
        return self.key("q", *parts)

    @property
    def query_prefix(self) -> str:
        return self.key("q", "")

    # ---------------------------------------------------------------- guardar
    def _strip(self, value):
        """Cópia do model sem as colunas de `exclude` (é como ele fica no cache)."""
        return decode(self.model, encode(value, self.exclude))

    async def _remember(self, key: str, value, ttl: timedelta | None = None) -> None:
        try:
            await self.cache.cache_set(key, encode(value, self.exclude), ttl or self.ttl)
        except ex.AppException as e:
            self.log.warning("Não guardei %s no cache: %s", key, e.message)

    async def _remember_list(self, key: str, values: list, ttl: timedelta | None = None) -> None:
        try:
            await self.cache.cache_set(key, [encode(v, self.exclude) for v in values], ttl or self.ttl)
        except ex.AppException as e:
            self.log.warning("Não guardei %s no cache: %s", key, e.message)

    # ---------------------------------------------------------------- ler
    async def _cached_one(self, key: str, loader: Callable[[], Awaitable[Any]], *, ttl: timedelta | None = None,
                          transform: Callable[[Any], Any] | None = None,
                          cacheable: Callable[[Any], bool] | None = None):
        """Um registro: do cache, ou do banco (e então guardado). `transform` ajusta o resultado do banco antes de
        guardar e devolver; `cacheable` decide se vale guardar."""
        hit = await self.cache.cache_get(key)
        if hit is not None:
            try:
                value = decode(self.model, hit)
                self.log.debug("Cache hit: %s", key)
                return value
            except ex.AppException:
                await self.cache.cache_evict(key)
        value = await loader()
        if value is None:
            return None
        if transform is not None:
            value = transform(value)
        if cacheable is None or cacheable(value):
            await self._remember(key, value, ttl)
        return value

    async def _cached_list(self, key: str, loader: Callable[[], Awaitable[list]], *, ttl: timedelta | None = None):
        """Uma lista (a lista vazia também é um resultado válido e é guardada)."""
        hit = await self.cache.cache_get(key)
        if isinstance(hit, list):
            try:
                values = [decode(self.model, item) for item in hit]
                self.log.debug("Cache hit: %s", key)
                return values
            except ex.AppException:
                await self.cache.cache_evict(key)
        values = await loader()
        await self._remember_list(key, values, ttl)
        return values

    async def _cached_value(self, key: str, loader: Callable[[], Awaitable[Any]], *, ttl: timedelta | None = None,
                            post: Callable[[Any], Any] | None = None):
        """Um valor simples (número, booleano, lista de textos...), guardado como {"v": valor}."""
        hit = await self.cache.cache_get(key)
        if isinstance(hit, dict) and "v" in hit:
            self.log.debug("Cache hit: %s", key)
            return post(hit["v"]) if post else hit["v"]
        value = await loader()
        stored = sorted(value) if isinstance(value, (set, frozenset)) else value
        await self.cache.cache_set(key, {"v": stored}, ttl or SHORT)
        return value

    # ---------------------------------------------------------------- escrever
    async def _create(self, operation: Callable[[], Awaitable[Any]], *, also: tuple[str, ...] = (),
                      key_of: Callable[[Any], str | None] | None = None):
        """Faz a operação, guarda o resultado com TTL e apaga as listas e consultas da tabela (e de `also`)."""
        result = await operation()
        key = key_of(result) if key_of else self.id_key(getattr(result, "id", None))
        if key is not None and result is not None:
            await self._remember(key, result)
        await self.cache.cache_evict_prefix(self.query_prefix)
        for prefix in also:
            await self.cache.cache_evict_prefix(prefix)
        return result

    async def _mutate(self, operation: Callable[[], Awaitable[Any]], *, also: tuple[str, ...] = ()):
        """Atualizar ou apagar: apaga o cache da tabela (e de `also`), faz a operação e apaga de novo."""
        await self._invalidate(also)
        result = await operation()
        await self._invalidate(also)
        return result

    async def _invalidate(self, also: tuple[str, ...] = ()) -> None:
        for prefix in (self.prefix, *also):
            await self.cache.cache_evict_prefix(prefix)


class PhotoAside(BaseAside):
    """Foto de usuário, empresa ou vaga. Fotos acima de MAX_PHOTO_BYTES passam direto, sem cache."""

    async def find(self, owner_id: int):
        return await self._cached_one(self.id_key(owner_id), lambda: self.ops.find(owner_id),
                                      cacheable=lambda p: len(p.content or b"") <= MAX_PHOTO_BYTES)

    async def exists(self, owner_id: int) -> bool:
        return await self._cached_value(self.query_key("exists", owner_id), lambda: self.ops.exists(owner_id))

    async def save(self, owner_id: int, content: bytes, content_type: str):
        """Grava ou troca a foto (é uma atualização: o cache do dono é apagado)."""
        return await self._mutate(lambda: self.ops.save(owner_id, content, content_type))

    async def delete(self, owner_id: int) -> bool:
        return await self._mutate(lambda: self.ops.delete(owner_id))
