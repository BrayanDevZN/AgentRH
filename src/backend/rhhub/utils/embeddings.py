"""Embeddings e reranking (sentence-transformers).

- `Embedder` gera os vetores de texto. Sem EMBEDDING_MODEL, usa o modelo padrão (ver config.settings).
- `Reranker` é um cross-encoder: relê cada par (busca, texto) e dá uma nota para reordenar os candidatos que a busca
  vetorial trouxe. É mais preciso que o vetor, mas lento, por isso só deve ver os candidatos. RERANKING_MODEL=none desliga.

Os modelos carregam uma vez (`warm_up`) e rodam fora do loop, porque bloqueiam a CPU/GPU.
`build_embedder` e `build_reranker` montam cada um a partir do Settings.
"""

from __future__ import annotations

import asyncio

import exceptions as ex
from config.settings import Qdrant as QdrantSettings
from config.settings import Settings
from logs import log as _log

log = _log.getChild("embeddings")


class Embedder:
    """Carrega o modelo uma vez e gera os vetores fora do loop."""

    def __init__(self, model_name: str, expected_dimension: int | None = None):
        self.model_name = model_name
        self._wanted = expected_dimension
        self.dimension: int | None = expected_dimension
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
        log.info("Carregando o modelo de embeddings %s", self.model_name)
        try:
            from sentence_transformers import SentenceTransformer

            model = SentenceTransformer(self.model_name)
            detected = int(model.get_sentence_embedding_dimension())
        except Exception as e:  # noqa: BLE001 - modelo inexistente, sem rede, sem memória...
            log.error("Não foi possível carregar o modelo de embeddings %s: %r", self.model_name, e)
            raise ex.ServiceUnavailable(f"Modelo de embeddings indisponível: {self.model_name}") from e
        if self._wanted is not None and detected != self._wanted:
            log.critical("EMBEDDING_DIMENSION=%d, mas o modelo %s gera %d dimensões", self._wanted, self.model_name,
                         detected)
            raise ex.ConfigurationError(f"EMBEDDING_DIMENSION={self._wanted}, mas o modelo {self.model_name} gera "
                                        f"vetores de {detected} dimensões")
        self.dimension = detected
        log.info("Modelo de embeddings pronto (%d dimensões)", detected)
        return model

    async def embed(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        await self.warm_up()
        try:
            vectors = await asyncio.to_thread(lambda: self._model.encode(texts, normalize_embeddings=True))
        except Exception as e:  # noqa: BLE001
            log.error("Falha ao gerar embeddings de %d texto(s): %r", len(texts), e)
            raise ex.ServiceUnavailable("Não foi possível gerar os embeddings") from e
        return [list(map(float, v)) for v in vectors]

    async def embed_one(self, text: str) -> list[float]:
        if not text or not text.strip():
            log.warning("Embedding pedido para texto vazio")
            raise ex.Invalid("Texto vazio: não há o que vetorizar")
        return (await self.embed([text]))[0]


class Reranker:
    """Cross-encoder: dá uma nota para cada par (texto da busca, texto do candidato). A nota é o valor bruto do modelo
    (logit), sem sigmoide: com a sigmoide, qualquer par bom satura em 1,0 e a ordem se perde. Serve só para ordenar."""

    def __init__(self, model_name: str):
        self.model_name = model_name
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
        log.info("Carregando o modelo de reranking %s", self.model_name)
        try:
            from sentence_transformers import CrossEncoder

            model = CrossEncoder(self.model_name)
        except Exception as e:  # noqa: BLE001
            log.error("Não foi possível carregar o modelo de reranking %s: %r", self.model_name, e)
            raise ex.ServiceUnavailable(f"Modelo de reranking indisponível: {self.model_name}") from e
        log.info("Modelo de reranking pronto")
        return model

    async def score(self, pairs: list[tuple[str, str]]) -> list[float]:
        if not pairs:
            return []
        await self.warm_up()
        try:
            return await asyncio.to_thread(self._predict, pairs)
        except Exception as e:  # noqa: BLE001
            log.error("Falha no reranking de %d par(es): %r", len(pairs), e)
            raise ex.ServiceUnavailable("Não foi possível reordenar os candidatos") from e

    async def rank(self, query: str, texts: list[str]) -> list[tuple[int, float]]:
        """Índices dos textos do melhor para o pior, com a nota de cada um."""
        scores = await self.score([(query, t) for t in texts])
        return sorted(enumerate(scores), key=lambda item: item[1], reverse=True)

    def _predict(self, pairs: list[tuple[str, str]]) -> list[float]:
        from torch import nn

        try:
            raw = self._model.predict(pairs, batch_size=32, activation_fn=nn.Identity())
        except TypeError:  # versões antigas do sentence-transformers
            raw = self._model.predict(pairs, batch_size=32, activation_fct=nn.Identity())
        return [float(x) for x in raw]


def build_embedder(settings: Settings | QdrantSettings) -> Embedder:
    q = settings.qdrant if isinstance(settings, Settings) else settings
    return Embedder(q.model_name, q.expected_dimension)


def build_reranker(settings: Settings | QdrantSettings) -> Reranker | None:
    """None quando o reranking está desligado (RERANKING_MODEL=none)."""
    q = settings.qdrant if isinstance(settings, Settings) else settings
    name = q.reranker_name
    if name is None:
        log.info("Reranking: desligado")
        return None
    return Reranker(name)
