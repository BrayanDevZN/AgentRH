"""Provedores de IA. OpenAI e Groq expõem a mesma API /chat/completions; só mudam URL, chave e modelo."""

from __future__ import annotations

import asyncio
import logging

import httpx

from rhhub.infra.config.settings import Settings

log = logging.getLogger(__name__)

RATE_LIMIT_RETRIES = 2
DEFAULT_WAIT = 20.0
MAX_WAIT = 60.0

FIXED_RESPONSE = ("aproved | Resultado da sua candidatura | "
                  "<html><body><p>Seu currículo foi aprovado (resposta fixa de teste).</p></body></html>")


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
        raise AiException("Nenhuma chave de IA configurada (OPENAI_API_KEY ou GROQ_API_KEY)")


class OpenAiCompatibleProvider:
    def __init__(self, name: str, api_key: str, model: str, base_url: str, timeout: float,
                 transport: httpx.AsyncBaseTransport | None = None):
        self.name = name
        self.model = model
        self.timeout = timeout
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"), timeout=timeout, transport=transport,
            headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"})

    async def complete(self, system_prompt: str, user_input: str) -> str:
        body = {"model": self.model, "messages": [{"role": "system", "content": system_prompt},
                                                  {"role": "user", "content": user_input}]}
        retries = 0
        while True:
            try:
                response = await self._client.post("/chat/completions", json=body)
                if response.status_code == 429 and retries < RATE_LIMIT_RETRIES:
                    wait = self._retry_after(response)
                    retries += 1
                    log.warning("%s: limite de taxa (429), esperando %ds para tentar de novo", self.name, wait)
                    await asyncio.sleep(wait)
                    continue
                response.raise_for_status()
                content = ((response.json().get("choices") or [{}])[0].get("message") or {}).get("content")
            except httpx.HTTPStatusError as e:
                text = e.response.text
                raise AiException(f"Falha ao chamar {self.name}: HTTP {e.response.status_code}"
                                  + (f" {text[:300]}…" if len(text) > 300 else f" {text}" if text else "")) from e
            except (httpx.HTTPError, ValueError) as e:
                raise AiException(f"Falha ao chamar {self.name}: {type(e).__name__} {e}") from e
            if not content or not str(content).strip():
                raise AiException(f"Resposta vazia de {self.name}")
            return str(content)

    @staticmethod
    def _retry_after(response: httpx.Response) -> float:
        header = response.headers.get("Retry-After")
        if header:
            try:
                return min(max(float(header.strip()), 1.0), MAX_WAIT)
            except ValueError:
                pass
        return DEFAULT_WAIT

    async def close(self) -> None:
        await self._client.aclose()


def build_provider(settings: Settings):
    """test usa a resposta fixa; senão OpenAI, depois Groq; sem nenhuma chave, falha ao usar."""
    ai = settings.ai
    if settings.is_test:
        return FixedAiProvider()
    if ai.openai_key.strip():
        return OpenAiCompatibleProvider("openai", ai.openai_key.strip(), ai.openai_model, ai.openai_base_url,
                                        ai.timeout)
    if ai.groq_key.strip():
        return OpenAiCompatibleProvider("groq", ai.groq_key.strip(), ai.groq_model, ai.groq_base_url, ai.timeout)
    return MissingKeyProvider()
