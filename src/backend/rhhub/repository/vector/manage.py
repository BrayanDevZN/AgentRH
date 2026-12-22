"""Junta tudo do Qdrant: conexão, modelos de embeddings e reranking e as duas buscas (vagas e currículos).

    vector = VectorManager.from_settings(settings)
    await vector.start()                       # carrega os modelos e testa o Qdrant
    await vector.vacancy_vector_store.upsert(vacancy.id, vacancy.name, vacancy.description)
    hits = await vector.vacancy_vector_store.query_many(trechos_do_curriculo)
    await vector.close()
"""

from __future__ import annotations

from config.settings import Settings
from logs import log as _log
from utils.embeddings import Embedder, Reranker, build_embedder, build_reranker

from .chat import ChatVectorStore
from .connect import QdrantConnection
from .resume import ResumeVectorStore
from .vacancy import VacancyVectorStore

log = _log.getChild("vector.manage")


class VectorManager:
    def __init__(self, connection: QdrantConnection, embedder: Embedder, reranker: Reranker | None = None):
        self.connection, self.embedder, self.reranker = connection, embedder, reranker
        self.vacancy_vector_store = VacancyVectorStore(connection, embedder, reranker)
        self.resume_vector_store = ResumeVectorStore(connection, embedder, reranker)
        self.chat_vector_store = ChatVectorStore(connection, embedder)

    @staticmethod
    def from_settings(settings: Settings) -> "VectorManager":
        embedder = build_embedder(settings)
        return VectorManager(QdrantConnection(settings, embedder), embedder, build_reranker(settings))

    async def warm_up(self) -> None:
        """Carrega os modelos (embeddings e reranking)."""
        await self.vacancy_vector_store.warm_up()

    async def start(self) -> None:
        """Carrega os modelos e testa a conexão com o Qdrant."""
        log.info("Iniciando o Qdrant: %s", self.connection.description)
        await self.warm_up()
        await self.connection.test()

    async def test(self) -> None:
        await self.connection.test()

    async def close(self) -> None:
        await self.connection.close()
