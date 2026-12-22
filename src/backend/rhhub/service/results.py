"""O que as ferramentas trouxeram (só id e um resumo), no Redis, para o assistente consultar nas mensagens seguintes. O
histórico da conversa não guarda resultado de ferramenta. Perder isto não é grave (ele busca de novo): falha do Redis só
vira aviso no log."""

from __future__ import annotations

import json
from datetime import timedelta

import exceptions as ex
from logs import log as _log

log = _log.getChild("service.results")

TTL = timedelta(days=7)
MAX_REPLIES = 5   # quantas respostas com resultado ficam guardadas
MAX_ITEMS = 30    # itens de cada uma
MAX_SUMMARY = 160


def remember(seen: list[dict] | None, type_: str, id_: int, summary: str) -> None:
    """Anota um item na lista desta resposta, sem repetir e mantendo a ordem em que apareceu."""
    if seen is None or any((i["type"], i["id"]) == (type_, id_) for i in seen):
        return
    seen.append({"type": type_, "id": id_, "summary": " ".join(summary.split())[:MAX_SUMMARY]})


class ResultMemory:
    def __init__(self, cache):
        self.cache = cache

    @staticmethod
    def key(conversation_id: int) -> str:
        return f"assistant:results:{conversation_id}"

    async def get(self, conversation_id: int) -> list[list[dict]]:
        """Uma lista de itens por resposta, da mais antiga para a mais nova."""
        try:
            raw = await self.cache.get(self.key(conversation_id))
            return json.loads(raw) if raw else []
        except (ex.AppException, ValueError) as e:
            log.warning("Conversa %s: não foi possível ler os resultados: %r", conversation_id, e)
            return []

    async def add(self, conversation_id: int, items: list[dict]) -> None:
        if not items:
            return
        replies = [*await self.get(conversation_id), items[:MAX_ITEMS]][-MAX_REPLIES:]
        try:
            await self.cache.set(self.key(conversation_id), json.dumps(replies, ensure_ascii=False), TTL)
        except ex.AppException as e:
            log.warning("Conversa %s: resultados não guardados: %r", conversation_id, e)

    async def clear(self, conversation_id: int) -> None:
        try:
            await self.cache.delete(self.key(conversation_id))
        except ex.AppException as e:
            log.warning("Conversa %s: não foi possível apagar os resultados: %r", conversation_id, e)
