"""Busca vetorial das vagas: embeddings (sentence-transformers) + Qdrant.

- QDRANT_URL (e QDRANT_KEY): usa esse servidor. Sem URL, o Qdrant roda local, em disco (QDRANT_PATH). O modo local só
  aceita um processo por vez: com API e consumer separados, use o servidor. A API só abre o Qdrant se precisar buscar.
- A collection é criada se não existir, com a dimensão do modelo. Se ela já existe com outra dimensão, é erro (troque a
  collection ou o modelo; nada é apagado).
- O modelo de embeddings é carregado ao iniciar o app (`Embedder.warm_up`). EMBEDDING_MODEL vazio: o modelo padrão.
- Reranking: a busca vetorial traz os candidatos e um cross-encoder (RERANKING_MODEL, `none` desliga) relê cada par
  currículo + vaga e reordena. Ele é mais preciso que o vetor, mas lento, por isso só vê os candidatos.
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from pathlib import Path

from rhhub.infra.config.settings import Qdrant as QdrantSettings

log = logging.getLogger(__name__)

ID_FIELD = "vacancy_id"
SCROLL_PAGE = 256


class Embedder:
    """Carrega o modelo uma vez e gera os vetores fora do loop (o modelo roda na CPU/GPU e bloqueia)."""

    def __init__(self, settings: QdrantSettings):
        self.model_name = settings.model_name
        self._wanted = settings.expected_dimension
        self.dimension: int | None = self._wanted
        self._model = None
        self._lock = asyncio.Lock()

    @property
    def loaded(self) -> bool:
        return self._model is not None

    async def warm_up(self) -> None:
        async with self._lock:
            if self._model is None:
                self._model = await asyncio.to_thread(self._load)

    def _load(self):
        from sentence_transformers import SentenceTransformer

        log.info("Carregando o modelo de embeddings %s", self.model_name)
        model = SentenceTransformer(self.model_name)
        detected = int(model.get_sentence_embedding_dimension())
        if self._wanted is not None and detected != self._wanted:
            raise ValueError(f"EMBEDDING_DIMENSION={self._wanted}, mas o modelo {self.model_name} gera vetores de "
                             f"{detected} dimensões")
        self.dimension = detected
        log.info("Modelo de embeddings pronto (%d dimensões)", detected)
        return model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        await self.warm_up()
        vectors = await asyncio.to_thread(lambda: self._model.encode(texts, normalize_embeddings=True))
        return [list(map(float, v)) for v in vectors]


class Reranker:
    """Cross-encoder: dá uma nota para cada par (texto da busca, texto da vaga). A nota é o valor bruto do modelo
    (logit), sem sigmoide: com a sigmoide, qualquer par bom satura em 1,0 e a ordem se perde. Serve só para ordenar."""

    def __init__(self, model_name: str):
        self.model_name = model_name
        self._model = None
        self._lock = asyncio.Lock()

    async def warm_up(self) -> None:
        async with self._lock:
            if self._model is None:
                self._model = await asyncio.to_thread(self._load)

    def _load(self):
        from sentence_transformers import CrossEncoder

        log.info("Carregando o modelo de reranking %s", self.model_name)
        model = CrossEncoder(self.model_name)
        log.info("Modelo de reranking pronto")
        return model

    async def score(self, pairs: list[tuple[str, str]]) -> list[float]:
        await self.warm_up()
        return await asyncio.to_thread(self._predict, pairs)

    def _predict(self, pairs: list[tuple[str, str]]) -> list[float]:
        from torch import nn

        try:
            raw = self._model.predict(pairs, batch_size=32, activation_fn=nn.Identity())
        except TypeError:  # versões antigas do sentence-transformers
            raw = self._model.predict(pairs, batch_size=32, activation_fct=nn.Identity())
        return [float(x) for x in raw]


class VacancyVectorStore:
    """Cada vaga é um ponto: o vetor de "nome + descrição" e o payload {vacancy_id, name, description}."""

    def __init__(self, settings: QdrantSettings, embedder: Embedder, reranker: Reranker | None = None):
        self.settings, self.embedder, self.reranker = settings, embedder, reranker
        self._client = None
        self._ensured: set[str] = set()
        self._lock = asyncio.Lock()

    async def warm_up(self) -> None:
        """Carrega os modelos (embeddings e reranking) ao iniciar o app."""
        await self.embedder.warm_up()
        if self.reranker is not None:
            await self.reranker.warm_up()

    @property
    def collection(self) -> str:
        return self.settings.collection

    async def _get(self):
        async with self._lock:
            if self._client is None:
                from qdrant_client import AsyncQdrantClient

                await self.embedder.warm_up()  # a dimensão da collection vem do modelo
                if self.settings.has_url:
                    client = AsyncQdrantClient(url=self.settings.url.strip(),
                                               api_key=self.settings.key.strip() if self.settings.has_key else None)
                else:
                    Path(self.settings.path).mkdir(parents=True, exist_ok=True)
                    client = AsyncQdrantClient(path=self.settings.path)
                try:
                    await self._ensure_collection(client)
                except Exception:
                    await client.close()
                    raise
                self._client = client
            return self._client

    async def _ensure_collection(self, client, collection: str | None = None, id_field: str = ID_FIELD) -> None:
        from qdrant_client.models import Distance, PayloadSchemaType, VectorParams

        collection = collection or self.collection
        size = self.embedder.dimension
        if not await client.collection_exists(collection):
            try:
                await client.create_collection(collection, vectors_config=VectorParams(
                    size=size, distance=Distance.COSINE))
                log.info("Collection %s criada (%d dimensões)", collection, size)
            except Exception:  # noqa: BLE001 - outro processo criou primeiro
                if not await client.collection_exists(collection):
                    raise
        else:
            vectors = (await client.get_collection(collection)).config.params.vectors
            existing = getattr(vectors, "size", None)
            if existing is not None and existing != size:
                raise ValueError(f"A collection {collection} tem vetores de {existing} dimensões e o modelo "
                                 f"{self.embedder.model_name} gera {size}. Use outra collection.")
        try:
            await client.create_payload_index(collection, id_field, PayloadSchemaType.INTEGER)
        except Exception:  # noqa: BLE001 - já existe (o modo local ignora índices)
            pass

    async def client_for(self, collection: str, id_field: str):
        """O mesmo cliente, com outra collection garantida (a dos currículos salvos)."""
        client = await self._get()
        async with self._lock:
            if collection not in self._ensured:
                await self._ensure_collection(client, collection, id_field)
                self._ensured.add(collection)
        return client

    @staticmethod
    def _text(name: str, description: str) -> str:
        return f"{name}\n{description}".strip()

    async def upsert(self, vacancy_id: int, name: str, description: str) -> None:
        """Cria ou atualiza a vaga (o id do ponto é o id da vaga, então repetir não duplica)."""
        from qdrant_client.models import PointStruct

        (vector,) = await self.embedder.embed([self._text(name, description)])
        client = await self._get()
        await client.upsert(self.collection, points=[PointStruct(
            id=vacancy_id, vector=vector,
            payload={ID_FIELD: vacancy_id, "name": name, "description": description})])

    async def delete(self, vacancy_id: int) -> None:
        """Apaga os pontos cujo payload tem esse id de vaga."""
        from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

        client = await self._get()
        await client.delete(self.collection, points_selector=FilterSelector(filter=Filter(
            must=[FieldCondition(key=ID_FIELD, match=MatchValue(value=vacancy_id))])))

    async def query(self, text: str, limit: int = 10, min_score: float | None = None) -> list[dict]:
        """As vagas mais parecidas com o texto (ex.: o currículo), da mais para a menos parecida."""
        (vector,) = await self.embedder.embed([text])
        client = await self._get()
        found = await client.query_points(self.collection, query=vector, limit=limit, score_threshold=min_score,
                                          with_payload=True)
        return [{"vacancy_id": p.payload[ID_FIELD], "name": p.payload.get("name"),
                 "description": p.payload.get("description"), "score": p.score} for p in found.points]

    async def query_many(self, texts: list[str], limit: int = 10, min_score: float | None = None,
                         candidates: int | None = None) -> list[dict]:
        """Busca com vários textos (os trechos de um currículo). 1) a busca vetorial traz `candidates` vagas; 2) o
        reranking relê cada par trecho + vaga e define a **ordem**. `score` é sempre a similaridade de cosseno do
        vetor (0 a 1, o valor real), e `rerank_score` é a nota bruta do reranking (só serve para comparar)."""
        if not texts:
            return []
        found = await self._vector_search(texts, candidates or limit, min_score)
        if self.reranker is not None and found:
            pairs = [(t, f"{h['name']}\n{h['description']}") for h in found for t in texts]
            scores = await self.reranker.score(pairs)
            for i, hit in enumerate(found):
                per_chunk = sorted(scores[i * len(texts):(i + 1) * len(texts)], reverse=True)
                top = per_chunk[:3]  # a média dos melhores trechos pesa mais que um trecho isolado
                hit["rerank_score"] = sum(top) / len(top)
            found.sort(key=lambda h: h["rerank_score"], reverse=True)
        return found[:limit]

    async def _vector_search(self, texts: list[str], limit: int, min_score: float | None) -> list[dict]:
        vectors = await self.embedder.embed(texts)
        client = await self._get()
        found = await asyncio.gather(*(client.query_points(
            self.collection, query=v, limit=limit, score_threshold=min_score, with_payload=True) for v in vectors))
        best: dict[int, dict] = {}
        for result in found:
            for p in result.points:
                vacancy_id = p.payload[ID_FIELD]
                if vacancy_id not in best or p.score > best[vacancy_id]["score"]:
                    best[vacancy_id] = {"vacancy_id": vacancy_id, "name": p.payload.get("name"),
                                        "description": p.payload.get("description"), "score": p.score}
        return sorted(best.values(), key=lambda h: h["score"], reverse=True)[:limit]

    async def ids(self) -> set[int]:
        """Os ids de vaga que estão no Qdrant."""
        client = await self._get()
        found: set[int] = set()
        offset = None
        while True:
            points, offset = await client.scroll(self.collection, limit=SCROLL_PAGE, offset=offset,
                                                 with_payload=[ID_FIELD], with_vectors=False)
            found.update(int(p.payload[ID_FIELD]) for p in points if p.payload and ID_FIELD in p.payload)
            if offset is None:
                return found

    async def close(self) -> None:
        client, self._client = self._client, None
        if client is not None:
            try:
                await client.close()
            except Exception:  # noqa: BLE001
                pass


RESUME_ID_FIELD = "saved_resume_id"


class ResumeVectorStore:
    """Currículos salvos para a busca de candidatos. Cada currículo vira vários pontos (um por trecho), com o vetor do
    trecho e o payload {saved_resume_id, user_id, chunk, text}; o primeiro trecho leva também o `content` inteiro."""

    def __init__(self, vacancy_store: VacancyVectorStore):
        self.base = vacancy_store

    @property
    def collection(self) -> str:
        return self.base.settings.resumes_collection

    async def _client(self):
        return await self.base.client_for(self.collection, RESUME_ID_FIELD)

    @staticmethod
    def _point_id(saved_resume_id: int, chunk: int) -> str:
        return str(uuid.uuid5(uuid.NAMESPACE_URL, f"rhhub/saved-resume/{saved_resume_id}/{chunk}"))

    async def upsert(self, saved_resume_id: int, user_id: int, content: str, parts: list[str]) -> None:
        """Troca os pontos do currículo pelos novos (apaga os antigos primeiro: o texto pode ter ficado menor)."""
        from qdrant_client.models import PointStruct

        vectors = await self.base.embedder.embed(parts)
        await self.delete(saved_resume_id)
        client = await self._client()
        points = [PointStruct(
            id=self._point_id(saved_resume_id, i), vector=vector,
            payload={RESUME_ID_FIELD: saved_resume_id, "user_id": user_id, "chunk": i, "text": part,
                     **({"content": content} if i == 0 else {})})
            for i, (part, vector) in enumerate(zip(parts, vectors))]
        if points:
            await client.upsert(self.collection, points=points)

    async def delete(self, saved_resume_id: int) -> None:
        from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

        client = await self._client()
        await client.delete(self.collection, points_selector=FilterSelector(filter=Filter(
            must=[FieldCondition(key=RESUME_ID_FIELD, match=MatchValue(value=saved_resume_id))])))

    async def query(self, text: str, limit: int = 10, min_score: float | None = None,
                    candidates: int | None = None) -> list[dict]:
        """Os currículos mais parecidos com o texto da vaga. A busca vetorial traz os melhores trechos; cada currículo
        fica com o seu melhor trecho (`score`, cosseno de 0 a 1) e, havendo reranking, o cross-encoder relê vaga +
        trecho e define a ordem (`rerank_score` é a nota bruta, só serve para comparar)."""
        (vector,) = await self.base.embedder.embed([text])
        client = await self._client()
        pool = (candidates or limit) * 3  # vários trechos do mesmo currículo disputam as vagas da lista
        found = await client.query_points(self.collection, query=vector, limit=pool, score_threshold=min_score,
                                          with_payload=True)
        best: dict[int, dict] = {}
        for p in found.points:
            rid = int(p.payload[RESUME_ID_FIELD])
            if rid not in best or p.score > best[rid]["score"]:
                best[rid] = {"saved_resume_id": rid, "user_id": p.payload.get("user_id"), "score": p.score,
                             "text": p.payload.get("text", "")}
        hits = sorted(best.values(), key=lambda h: h["score"], reverse=True)[:candidates or limit]
        reranker = self.base.reranker
        if reranker is not None and hits:
            scores = await reranker.score([(text, h["text"]) for h in hits])
            for hit, score in zip(hits, scores):
                hit["rerank_score"] = score
            hits.sort(key=lambda h: h["rerank_score"], reverse=True)
        return hits[:limit]

    async def ids(self) -> set[int]:
        """Os ids de currículo salvo que estão no Qdrant."""
        client = await self._client()
        found: set[int] = set()
        offset = None
        while True:
            points, offset = await client.scroll(self.collection, limit=SCROLL_PAGE, offset=offset,
                                                 with_payload=[RESUME_ID_FIELD], with_vectors=False)
            found.update(int(p.payload[RESUME_ID_FIELD]) for p in points if p.payload and RESUME_ID_FIELD in p.payload)
            if offset is None:
                return found
