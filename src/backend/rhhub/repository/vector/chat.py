"""Memória do assistente: cada troca (mensagem da pessoa + resposta) vira um ponto. O vetor é do JSON
{"user": ..., "assistant": ...} e o payload guarda conversation_id, chat_id, user_id, type, user e assistant.

Toda busca filtra por user_id **e** por conversation_id: a memória de uma pessoa nunca aparece para outra, nem a de um
chat no outro."""

from __future__ import annotations

import json

import exceptions as ex
from logs import log as _log
from utils.embeddings import Embedder

from .connect import QdrantConnection

log = _log.getChild("vector.chat")

ID_FIELD = "chat_id"
INDEXES = {"conversation_id": "INTEGER", "user_id": "INTEGER"}
SCROLL_PAGE = 256
MAX_TEXT_CHARS = 8000  # o que vai para o vetor: o resto da troca fica só no banco


FILE_EXCERPT_CHARS = 1500  # do conteúdo de cada arquivo, o começo entra no vetor (o modelo só lê o início de qualquer jeito)


def memory_text(user: str, assistant: str, files: list[dict] | None = None) -> str:
    """O JSON da troca, que é o que vira vetor. Com arquivos, o começo do conteúdo de cada um vai junto: é assim que a
    busca acha a troca pelo que o arquivo diz (no payload fica só o nome)."""
    data: dict = {"user": user, "assistant": assistant}
    if files:
        data["files"] = [{"name": f.get("name"), "content": (f.get("text") or "")[:FILE_EXCERPT_CHARS]} for f in files]
    return json.dumps(data, ensure_ascii=False)[:MAX_TEXT_CHARS]


class ChatVectorStore:
    def __init__(self, connection: QdrantConnection, embedder: Embedder):
        self.connection, self.embedder = connection, embedder

    @property
    def collection(self) -> str:
        return self.connection.settings.chats_collection

    async def _client(self):
        return await self.connection.client_for(self.collection, ID_FIELD, INDEXES)

    async def upsert(self, chat_id: int, conversation_id: int, user_id: int, user: str, assistant: str,
                     type_: str = "text", files: list[dict] | None = None) -> None:
        """Cria ou atualiza a troca (o id do ponto é o id dela, então repetir não duplica)."""
        if not (user or "").strip() and not (assistant or "").strip():
            log.warning("Troca %s vazia: não indexada", chat_id)
            raise ex.Invalid("A troca precisa ter texto para ser indexada")
        from qdrant_client.models import PointStruct

        vector = await self.embedder.embed_one(memory_text(user, assistant, files))
        client = await self._client()
        await self.connection.run(f"gravar a troca {chat_id}", client.upsert(self.collection, points=[PointStruct(
            id=chat_id, vector=vector,
            payload={ID_FIELD: chat_id, "conversation_id": conversation_id, "user_id": user_id, "type": type_,
                     "user": user, "assistant": assistant,
                     "files": [{"id": f["id"], "name": f["name"], "type": f["type"]} for f in files or []]})]))
        log.info("Troca %s indexada (conversa %s)", chat_id, conversation_id)

    async def delete(self, chat_id: int) -> None:
        from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

        client = await self._client()
        await self.connection.run(f"apagar a troca {chat_id}", client.delete(
            self.collection, points_selector=FilterSelector(filter=Filter(
                must=[FieldCondition(key=ID_FIELD, match=MatchValue(value=chat_id))]))))
        log.info("Troca %s removida do índice", chat_id)

    async def delete_conversation(self, conversation_id: int) -> None:
        """Apaga todas as trocas de uma conversa."""
        from qdrant_client.models import FieldCondition, Filter, FilterSelector, MatchValue

        client = await self._client()
        await self.connection.run(f"apagar a conversa {conversation_id}", client.delete(
            self.collection, points_selector=FilterSelector(filter=Filter(
                must=[FieldCondition(key="conversation_id", match=MatchValue(value=conversation_id))]))))
        log.info("Conversa %s removida do índice", conversation_id)

    async def query(self, text: str, user_id: int, conversation_id: int, limit: int = 3,
                    exclude_ids: set[int] | None = None, min_score: float | None = None) -> list[dict]:
        """As trocas da conversa mais parecidas com o texto, da mais para a menos parecida. `exclude_ids`: as que já
        estão na janela de contexto, para não repetir."""
        from qdrant_client.models import FieldCondition, Filter, HasIdCondition, MatchValue

        must = [FieldCondition(key="user_id", match=MatchValue(value=user_id)),
                FieldCondition(key="conversation_id", match=MatchValue(value=conversation_id))]
        must_not = [HasIdCondition(has_id=sorted(exclude_ids))] if exclude_ids else None
        vector = await self.embedder.embed_one(text)
        client = await self._client()
        found = await self.connection.run("buscar na memória do assistente", client.query_points(
            self.collection, query=vector, limit=limit, score_threshold=min_score, with_payload=True,
            query_filter=Filter(must=must, must_not=must_not)))
        hits = [{"chat_id": p.payload[ID_FIELD], "type": p.payload.get("type"), "user": p.payload.get("user"),
                 "assistant": p.payload.get("assistant"), "files": p.payload.get("files") or [], "score": p.score}
                for p in found.points]
        log.debug("Memória do assistente: %d resultado(s)", len(hits))
        return hits

    async def ids(self) -> set[int]:
        """Os ids de troca que estão no Qdrant."""
        client = await self._client()
        found: set[int] = set()
        offset = None
        while True:
            points, offset = await self.connection.run("listar as trocas indexadas", client.scroll(
                self.collection, limit=SCROLL_PAGE, offset=offset, with_payload=[ID_FIELD], with_vectors=False))
            found.update(int(p.payload[ID_FIELD]) for p in points if p.payload and ID_FIELD in p.payload)
            if offset is None:
                return found
