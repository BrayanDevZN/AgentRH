"""Conexão com o Qdrant e garantia das collections.

- QDRANT_URL (e QDRANT_KEY): usa esse servidor. Sem URL, o Qdrant roda local, em disco (QDRANT_PATH). O modo local só
  aceita um processo por vez: com API e consumer separados, use o servidor.
- A collection é criada se não existir, com a dimensão do modelo de embeddings. Se ela já existe com outra dimensão,
  é erro (troque a collection ou o modelo; nada é apagado).
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable
from pathlib import Path

import exceptions as ex
from config.settings import Qdrant as QdrantSettings
from config.settings import Settings
from logs import log as _log
from utils.embeddings import Embedder

log = _log.getChild("vector.connect")


class QdrantConnection:
    def __init__(self, settings: QdrantSettings | Settings, embedder: Embedder):
        self.settings = settings.qdrant if isinstance(settings, Settings) else settings
        self.embedder = embedder
        self._client = None
        self._ensured: set[str] = set()
        self._lock = asyncio.Lock()

    @property
    def description(self) -> str:
        return self.settings.url.strip() if self.settings.has_url else f"disco local ({self.settings.path})"

    async def _open(self):
        try:
            from qdrant_client import AsyncQdrantClient

            if self.settings.has_url:
                return AsyncQdrantClient(url=self.settings.url.strip(),
                                         api_key=self.settings.key.strip() if self.settings.has_key else None)
            Path(self.settings.path).mkdir(parents=True, exist_ok=True)
            return AsyncQdrantClient(path=self.settings.path)
        except Exception as e:  # noqa: BLE001 - pacote ausente, disco, banco local já aberto por outro processo
            log.error("Não foi possível abrir o Qdrant (%s): %r", self.description, e)
            raise ex.ServiceUnavailable("Qdrant indisponível") from e

    async def run(self, what: str, call: Awaitable):
        """Executa uma chamada ao Qdrant; falha vira ServiceUnavailable (com log)."""
        try:
            return await call
        except ex.AppException:
            raise
        except Exception as e:  # noqa: BLE001 - rede, servidor, collection
            log.error("Falha no Qdrant ao %s: %r", what, e)
            raise ex.ServiceUnavailable("Qdrant indisponível") from e

    async def client_for(self, collection: str, id_field: str, indexes: dict | None = None):
        """O cliente (aberto uma vez), com a collection garantida."""
        async with self._lock:
            if self._client is None:
                await self.embedder.warm_up()  # a dimensão da collection vem do modelo
                self._client = await self._open()
                log.info("Qdrant aberto: %s", self.description)
            if collection not in self._ensured:
                await self._ensure_collection(self._client, collection, id_field, indexes or {})
                self._ensured.add(collection)
            return self._client

    async def _ensure_collection(self, client, collection: str, id_field: str, indexes: dict) -> None:
        from qdrant_client.models import Distance, PayloadSchemaType, VectorParams

        size = self.embedder.dimension
        if not await self.run(f"checar a collection {collection}", client.collection_exists(collection)):
            try:
                await client.create_collection(collection, vectors_config=VectorParams(
                    size=size, distance=Distance.COSINE))
                log.info("Collection %s criada (%d dimensões)", collection, size)
            except Exception as e:  # noqa: BLE001 - outro processo criou primeiro
                if not await self.run(f"checar a collection {collection}", client.collection_exists(collection)):
                    log.error("Não foi possível criar a collection %s: %r", collection, e)
                    raise ex.ServiceUnavailable(f"Não foi possível criar a collection {collection}") from e
        else:
            info = await self.run(f"ler a collection {collection}", client.get_collection(collection))
            existing = getattr(info.config.params.vectors, "size", None)
            if existing is not None and existing != size:
                log.critical("Collection %s tem vetores de %d dimensões, o modelo %s gera %d", collection, existing,
                             self.embedder.model_name, size)
                raise ex.ConfigurationError(
                    f"A collection {collection} tem vetores de {existing} dimensões e o modelo "
                    f"{self.embedder.model_name} gera {size}. Use outra collection.")
        fields = {id_field: PayloadSchemaType.INTEGER, **{k: getattr(PayloadSchemaType, v) for k, v in indexes.items()}}
        for field, schema in fields.items():
            try:
                await client.create_payload_index(collection, field, schema)
            except Exception:  # noqa: BLE001 - já existe (o modo local ignora índices)
                log.debug("Índice de %s.%s já existe ou não é suportado", collection, field)

    async def test(self) -> None:
        """Abre o Qdrant e lista as collections. Levanta ServiceUnavailable se não responde."""
        client = await self.client_for(self.settings.collection, "vacancy_id")
        await self.run("listar as collections", client.get_collections())
        log.info("Conexão com o Qdrant ok (%s)", self.description)

    async def close(self) -> None:
        client, self._client = self._client, None
        self._ensured.clear()
        if client is not None:
            try:
                await client.close()
            except Exception as e:  # noqa: BLE001
                log.warning("Falha ao fechar o Qdrant: %r", e)
                return
            log.info("Qdrant encerrado")
