"""Currículos salvos para a busca de candidatos. Cada currículo vira vários pontos (um por trecho), com o vetor do
trecho e o payload {saved_resume_id, user_id, chunk, text}; o primeiro trecho leva também o `content` inteiro."""

from __future__ import annotations

import uuid

import exceptions as ex
from logs import log as _log
from utils.embeddings import Embedder, Reranker

from .connect import QdrantConnection

log = _log.getChild("vector.resume")

RESUME_ID_FIELD = "saved_resume_id"
SCROLL_PAGE = 256
POOL_FACTOR = 3  # vários trechos do mesmo currículo disputam as vagas da lista


class ResumeVectorStore:
    def __init__(self, connection: QdrantConnection, embedder: Embedder, reranker: Reranker | None = None):
        self.connection, self.embedder, self.reranker = connection, embedder, reranker

    @property
    def collection(self) -> str:
        return self.connection.settings.resumes_collection

    async def _client(self):
        return await self.connection.client_for(self.collection, RESUME_ID_FIELD)

    @staticmethod
    def _point_id(saved_resume_id: int, chunk: int) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"rhhub/saved-resume/{saved_resume_id}/{chunk}"))

    async def upsert(self, saved_resume_id: int, user_id: int, content: str, parts: list[str]) -> None:
        """Troca os pontos do currículo pelos novos (apaga os antigos primeiro: o texto pode ter ficado menor)."""
        parts = [p for p in parts if p and p.strip()]
        if not parts:
            log.warning("Currículo salvo %s sem texto: não indexado", saved_resume_id)
            raise ex.Invalid("O currículo não tem texto para indexar")
        from qdrant_client.models import PointStruct

        vectors = await self.embedder.embed(parts)
        await self.delete(saved_resume_id)
        client = await self._client()
        points = [PointStruct(
            id=self._point_id(saved_resume_id, i), vector=vector,
            payload={RESUME_ID_FIELD: saved_resume_id, "user_id": user_id, "chunk": i, "text": part,
                     **({"content": content} if i == 0 else {})})
            for i, (part, vector) in enumerate(zip(parts, vectors))]
        await self.connection.run(f"gravar o currículo {saved_resume_id}",
                                  client.upsert(self.collection, points=points))
        log.info("Currículo salvo %s indexado (%d trecho(s))", saved_resume_id, len(points))

    async def delete(self, saved_resume_id: int) -> None:
        from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

        client = await self._client()
        await self.connection.run(f"apagar o currículo {saved_resume_id}", client.delete(
            self.collection, points_selector=FilterSelector(filter=Filter(
                must=[FieldCondition(key=RESUME_ID_FIELD, match=MatchValue(value=saved_resume_id))]))))
        log.info("Currículo salvo %s removido do índice", saved_resume_id)

    async def query(self, text: str, limit: int = 10, min_score: float | None = None,
                    candidates: int | None = None) -> list[dict]:
        """Os currículos mais parecidos com o texto da vaga. A busca vetorial traz os melhores trechos; cada currículo
        fica com o seu melhor trecho (`score`, cosseno de 0 a 1) e, havendo reranking, o cross-encoder relê vaga +
        trecho e define a ordem (`rerank_score` é a nota bruta, só serve para comparar)."""
        vector = await self.embedder.embed_one(text)
        client = await self._client()
        pool = (candidates or limit) * POOL_FACTOR
        found = await self.connection.run("buscar currículos", client.query_points(
            self.collection, query=vector, limit=pool, score_threshold=min_score, with_payload=True))
        best: dict[int, dict] = {}
        for p in found.points:
            rid = int(p.payload[RESUME_ID_FIELD])
            if rid not in best or p.score > best[rid]["score"]:
                best[rid] = {"saved_resume_id": rid, "user_id": p.payload.get("user_id"), "score": p.score,
                             "text": p.payload.get("text", "")}
        hits = sorted(best.values(), key=lambda h: h["score"], reverse=True)[:candidates or limit]
        if self.reranker is not None and hits:
            scores = await self.reranker.score([(text, h["text"]) for h in hits])
            for hit, score in zip(hits, scores):
                hit["rerank_score"] = score
            hits.sort(key=lambda h: h["rerank_score"], reverse=True)
        log.debug("Busca de currículos: %d resultado(s)", min(len(hits), limit))
        return hits[:limit]

    async def ids(self) -> set[int]:
        """Os ids de currículo salvo que estão no Qdrant."""
        client = await self._client()
        found: set[int] = set()
        offset = None
        while True:
            points, offset = await self.connection.run("listar os currículos indexados", client.scroll(
                self.collection, limit=SCROLL_PAGE, offset=offset, with_payload=[RESUME_ID_FIELD],
                with_vectors=False))
            found.update(int(p.payload[RESUME_ID_FIELD]) for p in points if p.payload and RESUME_ID_FIELD in p.payload)
            if offset is None:
                return found
