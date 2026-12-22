"""Ações do assistente que esperam a pessoa permitir (atualizar, renomear e excluir currículo).

A lista fica no Redis até a pessoa apertar **Permitir** ou **Não permitir** em cada uma (a IA não executa). Mandar outra
mensagem descarta o que ficou sem resposta."""

from __future__ import annotations

import json
import secrets
from datetime import timedelta

import exceptions as ex
from logs import log as _log

log = _log.getChild("service.confirmations")

TTL = timedelta(minutes=10)


class PendingActions:
    def __init__(self, cache):
        self.cache = cache

    @staticmethod
    def key(conversation_id: int) -> str:
        return f"assistant:pending:{conversation_id}"

    async def put(self, conversation_id: int, actions: list[dict]) -> None:
        """Guarda a lista no lugar da anterior e dá um id a quem não tem. Sem Redis levanta ServiceUnavailable."""
        for action in actions:
            action.setdefault("id", secrets.token_hex(8))
        await self.cache.set(self.key(conversation_id), json.dumps(actions), TTL)
        log.info("Conversa %s: %d ação(ões) esperando permissão", conversation_id, len(actions))

    async def peek(self, conversation_id: int) -> list[dict]:
        """As ações esperando, sem retirá-las. Redis fora do ar não derruba a conversa: só não há o que permitir."""
        try:
            raw = await self.cache.get(self.key(conversation_id))
            found = json.loads(raw) if raw else []
            return found if isinstance(found, list) else []
        except (ex.AppException, ValueError) as e:
            log.warning("Conversa %s: não foi possível ler as ações pendentes: %r", conversation_id, e)
            return []

    async def take(self, conversation_id: int) -> list[dict]:
        """Retira a lista. Só quem consegue apagar a chave fica com ela: dois cliques não executam duas vezes."""
        actions = await self.peek(conversation_id)
        if not actions:
            return []
        try:
            return actions if await self.cache.delete(self.key(conversation_id)) else []
        except ex.AppException as e:
            log.warning("Conversa %s: não foi possível retirar as ações pendentes: %r", conversation_id, e)
            return []
