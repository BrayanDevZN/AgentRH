"""A janela de contexto do assistente: as últimas 5 trocas de cada conversa, no Redis, como uma lista de
{"user": ..., "assistant": ...}. É o que a IA lê a cada resposta; o resto da conversa fica no banco e no Qdrant.

Quem responde chama `push` assim que a resposta termina, **antes** de publicar a troca no Kafka: assim a janela já
está certa quando a próxima mensagem chega, mesmo que o banco ainda não tenha gravado a anterior. Se a chave sumiu
(Redis reiniciado, prazo vencido), `get` refaz a janela a partir do banco (só o texto: nos arquivos de uma janela
refeita, ficam só as marcas que já estão no texto da troca)."""

from __future__ import annotations

from datetime import timedelta

from logs import log as _log
from repository.database.operations.chat import CONTEXT_WINDOW

log = _log.getChild("service.chat_window")

TTL = timedelta(days=1)


class ChatWindow:
    def __init__(self, cache, chat_aside, size: int = CONTEXT_WINDOW):
        self.cache, self.chats, self.size = cache, chat_aside, size

    @staticmethod
    def key(conversation_id: int) -> str:
        return f"chat:window:{conversation_id}"

    async def get(self, conversation_id: int) -> list[dict]:
        """As últimas trocas, da mais antiga para a mais nova."""
        found = await self.cache.cache_list_get(self.key(conversation_id))
        if found is not None:
            return found[-self.size:]
        rows = await self.chats.find_last(conversation_id, self.size)
        window = [{"user": c.user_message, "assistant": c.assistant_message} for c in rows]
        if window:
            await self.cache.cache_list_set(self.key(conversation_id), window, TTL)
            log.info("Janela da conversa %s refeita a partir do banco (%d troca(s))", conversation_id, len(window))
        return window

    async def push(self, conversation_id: int, user: str, assistant: str,
                   files: list[dict] | None = None) -> list[dict]:
        """Põe a troca no fim e descarta as mais antigas além do limite. `files`: [{"id", "name", "type"}], só os
        dados do arquivo, nunca o conteúdo."""
        entry = {"user": user, "assistant": assistant, **({"files": files} if files else {})}
        window = [*await self.get(conversation_id), entry][-self.size:]
        await self.cache.cache_list_set(self.key(conversation_id), window, TTL)
        return window

    async def clear(self, conversation_id: int) -> None:
        await self.cache.cache_evict(self.key(conversation_id))
