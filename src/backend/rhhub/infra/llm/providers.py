"""Comunicação com a IA via LangChain (ChatOpenAI).

Qualquer servidor compatível com a API da OpenAI funciona: basta informar a base URL. A chave é opcional (Ollama, vLLM e
LM Studio locais não pedem). Prioridade: LLM_BASE_URL (+ LLM_API_KEY opcional) > OPENAI_API_KEY > GROQ_API_KEY.
"""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

from rhhub.infra.config.settings import Settings

log = logging.getLogger(__name__)

RATE_LIMIT_RETRIES = 2  # o cliente da OpenAI repete 429 e erros transitórios respeitando o Retry-After
NO_KEY = "sem-chave"  # o cliente exige um texto; servidores que não pedem chave ignoram

FIXED_RESPONSE = ("aproved | Resultado da sua candidatura | "
                  "<!DOCTYPE html><html><body><p>Seu currículo foi aprovado (resposta fixa de teste).</p></body></html>")


class AiException(Exception):
    pass


class FixedAiProvider:
    """ENVIRONMENT=test: devolve sempre aprovado, no formato do prompt, sem chamar a rede."""

    name = "fixed"

    async def complete(self, system_prompt: str, user_input: str) -> str:
        return FIXED_RESPONSE


class MissingKeyProvider:
    name = "none"

    async def complete(self, system_prompt: str, user_input: str) -> str:
        raise AiException("Nenhuma IA configurada (defina LLM_BASE_URL, OPENAI_API_KEY ou GROQ_API_KEY)")


class LangChainProvider:
    """Chat de um modelo via LangChain. `model` pode ser trocado por um objeto de chat qualquer (testes)."""

    def __init__(self, name: str, model_name: str, base_url: str | None, api_key: str | None, timeout: float,
                 chat=None):
        self.name = name
        self.model_name = model_name
        self.chat = chat or ChatOpenAI(model=model_name, base_url=base_url or None, api_key=(api_key or NO_KEY),
                                       timeout=timeout, max_retries=RATE_LIMIT_RETRIES, temperature=0)

    async def complete(self, system_prompt: str, user_input: str) -> str:
        try:
            reply = await self.chat.ainvoke([SystemMessage(content=system_prompt), HumanMessage(content=user_input)])
        except Exception as e:  # noqa: BLE001 - qualquer falha do cliente vira AiException
            raise AiException(f"Falha ao chamar {self.name}: {type(e).__name__} {str(e)[:300]}") from e
        content = reply.content
        if isinstance(content, list):  # modelos que devolvem blocos de conteúdo
            content = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
        if not content or not str(content).strip():
            raise AiException(f"Resposta vazia de {self.name}")
        return str(content)

    async def close(self) -> None:
        return None


def build_provider(settings: Settings):
    """test usa a resposta fixa; senão a base URL genérica, depois OpenAI, depois Groq; sem nada, falha ao usar."""
    ai = settings.ai
    if settings.is_test:
        return FixedAiProvider()
    if ai.base_url.strip():
        return LangChainProvider("llm", ai.model.strip() or ai.openai_model, ai.base_url.strip(), ai.api_key.strip(),
                                 ai.timeout)
    if ai.openai_key.strip():
        return LangChainProvider("openai", ai.model.strip() or ai.openai_model, ai.openai_base_url,
                                 ai.openai_key.strip(), ai.timeout)
    if ai.groq_key.strip():
        return LangChainProvider("groq", ai.model.strip() or ai.groq_model, ai.groq_base_url, ai.groq_key.strip(),
                                 ai.timeout)
    return MissingKeyProvider()
