"""O cartão de perguntas esperando resposta, no Redis, para a tela mostrar de novo depois de recarregar. Perder o cartão
não é grave (a pessoa pode responder digitando): falha do Redis só vira aviso no log."""

from __future__ import annotations

import json
from datetime import timedelta

import exceptions as ex
from logs import log as _log

log = _log.getChild("service.forms")

TTL = timedelta(hours=1)


class QuestionForms:
    def __init__(self, cache):
        self.cache = cache

    @staticmethod
    def key(conversation_id: int) -> str:
        return f"assistant:form:{conversation_id}"

    async def put(self, conversation_id: int, questions: list[dict]) -> None:
        try:
            await self.cache.set(self.key(conversation_id), json.dumps(questions), TTL)
        except ex.AppException as e:
            log.warning("Conversa %s: cartão não guardado: %r", conversation_id, e)

    async def get(self, conversation_id: int) -> list[dict]:
        try:
            raw = await self.cache.get(self.key(conversation_id))
            return json.loads(raw) if raw else []
        except (ex.AppException, ValueError) as e:
            log.warning("Conversa %s: não foi possível ler o cartão: %r", conversation_id, e)
            return []

    async def clear(self, conversation_id: int) -> None:
        try:
            await self.cache.delete(self.key(conversation_id))
        except ex.AppException as e:
            log.warning("Conversa %s: não foi possível apagar o cartão: %r", conversation_id, e)
