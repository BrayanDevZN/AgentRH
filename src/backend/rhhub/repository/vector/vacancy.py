"""Busca vetorial das vagas: cada vaga é um ponto (vetor de "nome + descrição") com o payload {vacancy_id, name,
description} e os outros dados da vaga (requisitos, nicho, modelo de trabalho, estado, cidade...), que servem de filtro. A busca
vetorial traz os candidatos e o reranking (cross-encoder, se ligado) reordena."""

from __future__ import annotations

import asyncio

import exceptions as ex
from logs import log as _log
from utils.embeddings import Embedder, Reranker

from .connect import QdrantConnection

log = _log.getChild("vector.vacancy")

ID_FIELD = "vacancy_id"
SCROLL_PAGE = 256
TOP_CHUNKS = 3  # a média dos melhores trechos pesa mais que um trecho isolado
SCHEMA = 3  # versão do payload: ponto de versão antiga é regravado pelo reconcile
INDEXES = {"company_id": "INTEGER", "work_model": "KEYWORD", "niche": "TEXT", "state": "KEYWORD", "city": "KEYWORD",
           "neighborhood": "TEXT", "street": "TEXT", "zip_code": "KEYWORD"}


def build_filter(filters: dict | None):
    """Filtros opcionais da busca: company_id, work_model, state, city e zip_code (iguais) e niche, neighborhood e street
    (contêm as palavras)."""
    if not filters:
        return None
    from qdrant_client.models import FieldCondition, Filter, MatchText, MatchValue

    must = []
    for key in ("company_id", "work_model", "state", "city", "zip_code"):
        if filters.get(key) is not None:
            must.append(FieldCondition(key=key, match=MatchValue(value=filters[key])))
    for key in ("niche", "neighborhood", "street"):
        if filters.get(key):
            must.append(FieldCondition(key=key, match=MatchText(text=filters[key])))
    return Filter(must=must) if must else None


class VacancyVectorStore:
    def __init__(self, connection: QdrantConnection, embedder: Embedder, reranker: Reranker | None = None):
        self.connection, self.embedder, self.reranker = connection, embedder, reranker

    @property
    def collection(self) -> str:
        return self.connection.settings.collection

    async def _client(self):
        return await self.connection.client_for(self.collection, ID_FIELD, INDEXES)

    async def warm_up(self) -> None:
        """Carrega os modelos (embeddings e reranking) ao iniciar o app."""
        await self.embedder.warm_up()
        if self.reranker is not None:
            await self.reranker.warm_up()

    @staticmethod
    def _text(name: str, description: str) -> str:
        return f"{name}\n{description}".strip()

    async def upsert(self, vacancy_id: int, name: str, description: str, extra: dict | None = None) -> None:
        """Cria ou atualiza a vaga (o id do ponto é o id da vaga, então repetir não duplica). `extra`: o resto dos
        dados da vaga, que vai no payload."""
        if not name or not name.strip():
            log.warning("Vaga %s sem nome: não indexada", vacancy_id)
            raise ex.Invalid("A vaga precisa de nome para ser indexada")
        from qdrant_client.models import PointStruct

        vector = await self.embedder.embed_one(self._text(name, description or ""))
        client = await self._client()
        await self.connection.run(f"gravar a vaga {vacancy_id}", client.upsert(self.collection, points=[PointStruct(
            id=vacancy_id, vector=vector,
            payload={**(extra or {}), ID_FIELD: vacancy_id, "name": name, "description": description,
                     "v": SCHEMA})]))
        log.info("Vaga %s indexada", vacancy_id)

    async def delete(self, vacancy_id: int) -> None:
        """Apaga os pontos cujo payload tem esse id de vaga."""
        from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

        client = await self._client()
        await self.connection.run(f"apagar a vaga {vacancy_id}", client.delete(
            self.collection, points_selector=FilterSelector(filter=Filter(
                must=[FieldCondition(key=ID_FIELD, match=MatchValue(value=vacancy_id))]))))
        log.info("Vaga %s removida do índice", vacancy_id)

    async def query(self, text: str, limit: int = 10, min_score: float | None = None,
                    filters: dict | None = None) -> list[dict]:
        """As vagas mais parecidas com o texto (ex.: o currículo), da mais para a menos parecida."""
        vector = await self.embedder.embed_one(text)
        client = await self._client()
        found = await self.connection.run("buscar vagas", client.query_points(
            self.collection, query=vector, limit=limit, score_threshold=min_score, with_payload=True,
            query_filter=build_filter(filters)))
        hits = [{"vacancy_id": p.payload[ID_FIELD], "name": p.payload.get("name"),
                 "description": p.payload.get("description"), "score": p.score} for p in found.points]
        log.debug("Busca de vagas: %d resultado(s)", len(hits))
        return hits

    async def query_many(self, texts: list[str], limit: int = 10, min_score: float | None = None,
                         candidates: int | None = None, filters: dict | None = None) -> list[dict]:
        """Busca com vários textos (os trechos de um currículo). 1) a busca vetorial traz `candidates` vagas; 2) o
        reranking relê cada par trecho + vaga e define a **ordem**. `score` é sempre a similaridade de cosseno do
        vetor (0 a 1, o valor real), e `rerank_score` é a nota bruta do reranking (só serve para comparar)."""
        texts = [t for t in texts if t and t.strip()]
        if not texts:
            return []
        found = await self._vector_search(texts, candidates or limit, min_score, filters)
        if self.reranker is not None and found:
            pairs = [(t, f"{h['name']}\n{h['description']}") for h in found for t in texts]
            scores = await self.reranker.score(pairs)
            for i, hit in enumerate(found):
                per_chunk = sorted(scores[i * len(texts):(i + 1) * len(texts)], reverse=True)
                top = per_chunk[:TOP_CHUNKS]
                hit["rerank_score"] = sum(top) / len(top)
            found.sort(key=lambda h: h["rerank_score"], reverse=True)
        log.debug("Busca de vagas com %d trecho(s): %d resultado(s)", len(texts), min(len(found), limit))
        return found[:limit]

    async def _vector_search(self, texts: list[str], limit: int, min_score: float | None,
                             filters: dict | None = None) -> list[dict]:
        vectors = await self.embedder.embed(texts)
        client = await self._client()
        found = await self.connection.run("buscar vagas por trechos", asyncio.gather(*(client.query_points(
            self.collection, query=v, limit=limit, score_threshold=min_score, with_payload=True,
            query_filter=build_filter(filters)) for v in vectors)))
        best: dict[int, dict] = {}
        for result in found:
            for p in result.points:
                vacancy_id = p.payload[ID_FIELD]
                if vacancy_id not in best or p.score > best[vacancy_id]["score"]:
                    best[vacancy_id] = {"vacancy_id": vacancy_id, "name": p.payload.get("name"),
                                        "description": p.payload.get("description"), "score": p.score}
        return sorted(best.values(), key=lambda h: h["score"], reverse=True)[:limit]

    async def _scan(self) -> dict[int, int]:
        """id da vaga -> versão do payload, de tudo o que está no Qdrant."""
        client = await self._client()
        found: dict[int, int] = {}
        offset = None
        while True:
            points, offset = await self.connection.run("listar as vagas indexadas", client.scroll(
                self.collection, limit=SCROLL_PAGE, offset=offset, with_payload=[ID_FIELD, "v"], with_vectors=False))
            for p in points:
                if p.payload and ID_FIELD in p.payload:
                    found[int(p.payload[ID_FIELD])] = int(p.payload.get("v", 1))
            if offset is None:
                return found

    async def ids(self) -> set[int]:
        """Os ids de vaga que estão no Qdrant."""
        return set(await self._scan())

    async def outdated(self) -> set[int]:
        """Os ids gravados com um payload de versão antiga (sem os dados novos da vaga)."""
        return {i for i, version in (await self._scan()).items() if version < SCHEMA}
