"""Comunicação com a IA via LangChain (ChatOpenAI).

Qualquer servidor compatível com a API da OpenAI funciona: basta informar a base URL. A chave é opcional (Ollama, vLLM e
LM Studio locais não pedem). Prioridade: LLM_BASE_URL (+ LLM_API_KEY opcional) > OPENAI_API_KEY > GROQ_API_KEY.

    agent = build_agent(settings)
    texto = await agent.respond("JOB_DESCRIPTION: ...", prompts=["resume_analysis"])
"""

from __future__ import annotations

import re
from collections.abc import Sequence

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI

import exceptions as ex
from config.settings import Settings
from logs import log as _log

from .prompts import join_prompts

log = _log.getChild("agent")

RATE_LIMIT_RETRIES = 2  # o cliente da OpenAI repete 429 e erros transitórios respeitando o Retry-After
NO_KEY = "sem-chave"  # o cliente exige um texto; servidores que não pedem chave ignoram
MAX_ERROR_CHARS = 300

FIXED_RESPONSE = ("aproved | Resultado da sua candidatura | "
                  "<!DOCTYPE html><html><body><p>Seu currículo foi aprovado (resposta fixa de teste).</p></body></html>")


def _text(content) -> str:
    if isinstance(content, list):  # modelos que devolvem blocos de conteúdo
        return "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in content)
    return str(content or "")


class Agent:
    """Um modelo de chat. Junta os prompts de sistema, envia a mensagem do usuário e devolve o texto da resposta.
    `chat` pode ser trocado por um objeto de chat qualquer (testes)."""

    def __init__(self, name: str, model_name: str, base_url: str | None, api_key: str | None, timeout: float,
                 chat=None):
        self.name = name
        self.model_name = model_name
        self.chat = chat or ChatOpenAI(model=model_name, base_url=base_url or None, api_key=(api_key or NO_KEY),
                                       timeout=timeout, max_retries=RATE_LIMIT_RETRIES, temperature=0)

    async def respond(self, user_input: str, prompts: Sequence[str] = ()) -> str:
        """Junta os prompts (nomes de agent/prompts/*.md) e pergunta ao modelo."""
        system = join_prompts(*prompts) if prompts else ""
        return await self.complete(system, user_input)

    async def complete(self, system_prompt: str, user_input: str) -> str:
        if not user_input or not user_input.strip():
            log.warning("Mensagem vazia para a IA (%s)", self.name)
            raise ex.Invalid("Mensagem vazia: não há o que enviar à IA")
        messages = [HumanMessage(content=user_input)]
        if system_prompt.strip():
            messages.insert(0, SystemMessage(content=system_prompt))
        log.info("Chamando %s (%s): prompt de %d caracteres, mensagem de %d", self.name, self.model_name,
                 len(system_prompt), len(user_input))
        try:
            reply = await self.chat.ainvoke(messages)
        except Exception as e:  # noqa: BLE001 - qualquer falha do cliente vira AiError
            log.error("Falha ao chamar %s: %s %s", self.name, type(e).__name__, str(e)[:MAX_ERROR_CHARS])
            raise ex.AiError(f"Falha ao chamar {self.name}: {type(e).__name__} {str(e)[:MAX_ERROR_CHARS]}") from e
        content = _text(reply.content)
        if not content.strip():
            log.error("Resposta vazia de %s", self.name)
            raise ex.AiError(f"Resposta vazia de {self.name}")
        log.info("Resposta de %s recebida (%d caracteres)", self.name, len(content))
        return content

    async def close(self) -> None:
        return None


class FixedAgent:
    """ENVIRONMENT=test: devolve sempre aprovado, no formato do prompt (análise ou filtros de compatibilidade), sem chamar a rede."""

    name = "fixed"

    async def respond(self, user_input: str, prompts: Sequence[str] = ()) -> str:
        if "resume_choice" in prompts:  # escolhe o primeiro currículo da lista
            found = re.search(r"RESUME_(\d+):", user_input)
            return found[1] if found else FIXED_RESPONSE
        return "match" if any(p.endswith("_match") for p in prompts) else FIXED_RESPONSE

    async def complete(self, system_prompt: str, user_input: str) -> str:
        return FIXED_RESPONSE

    async def close(self) -> None:
        return None


class DisabledAgent:
    """Nenhuma IA configurada: a aplicação sobe, mas cada chamada falha com ServiceUnavailable."""

    name = "none"

    async def respond(self, user_input: str, prompts: Sequence[str] = ()) -> str:
        return await self.complete("", user_input)

    async def complete(self, system_prompt: str, user_input: str) -> str:
        log.error("IA chamada sem configuração (defina LLM_BASE_URL, OPENAI_API_KEY ou GROQ_API_KEY)")
        raise ex.ServiceUnavailable("Nenhuma IA configurada (defina LLM_BASE_URL, OPENAI_API_KEY ou GROQ_API_KEY)")

    async def close(self) -> None:
        return None


def build_agent(settings: Settings):
    """test usa a resposta fixa; senão a base URL genérica, depois OpenAI, depois Groq; sem nada, falha ao usar."""
    ai = settings.ai
    if settings.is_test:
        log.info("IA: resposta fixa de teste")
        return FixedAgent()
    if ai.base_url.strip():
        log.info("IA: servidor em %s", ai.base_url.strip())
        return Agent("llm", ai.model.strip() or ai.openai_model, ai.base_url.strip(), ai.api_key.strip(), ai.timeout)
    if ai.openai_key.strip():
        log.info("IA: OpenAI")
        return Agent("openai", ai.model.strip() or ai.openai_model, ai.openai_base_url, ai.openai_key.strip(),
                     ai.timeout)
    if ai.groq_key.strip():
        log.info("IA: Groq")
        return Agent("groq", ai.model.strip() or ai.groq_model, ai.groq_base_url, ai.groq_key.strip(), ai.timeout)
    log.warning("IA: desligada (faltam LLM_BASE_URL, OPENAI_API_KEY e GROQ_API_KEY)")
    return DisabledAgent()
