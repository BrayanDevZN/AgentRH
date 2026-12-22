"""Comunicação com a IA via LangChain (ChatOpenAI).

Qualquer servidor compatível com a API da OpenAI funciona: basta informar a base URL. A chave é opcional (Ollama, vLLM e
LM Studio locais não pedem). Prioridade: LLM_BASE_URL (+ LLM_API_KEY opcional) > OPENAI_API_KEY > GROQ_API_KEY.

    agent = build_agent(settings)
    texto = await agent.respond("JOB_DESCRIPTION: ...", prompts=["resume_analysis"])
"""

from __future__ import annotations

import asyncio
import base64
import copy
import re
from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass

from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_openai import ChatOpenAI

import exceptions as ex
from config.settings import Settings
from logs import log as _log
from utils.document import PdfDocxTextExtractor

from .prompts import join_prompts

log = _log.getChild("agent")

RATE_LIMIT_RETRIES = 2  # o cliente da OpenAI repete 429 e erros transitórios respeitando o Retry-After
NO_KEY = "sem-chave"  # o cliente exige um texto; servidores que não pedem chave ignoram
MAX_ERROR_CHARS = 300
MAX_TOOL_STEPS = 8  # quantas rodadas de ferramentas a IA pode fazer antes de ter que responder
FIXED_CHAT_RESPONSE = "Resposta fixa de teste do assistente."
MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_FILE_CHARS = 20_000  # do arquivo, só isto vai para a IA
FILE_CUT_NOTE = "\n[... the rest of the file was cut because it is too long ...]"

FIXED_RESPONSE = ("aproved | Resultado da sua candidatura | "
                  "<!DOCTYPE html><html><body><p>Seu currículo foi aprovado (resposta fixa de teste).</p></body></html>")


@dataclass(frozen=True)
class ToolCalled:
    """A IA chamou uma ferramenta (para a tela mostrar o que ela está fazendo)."""

    name: str


@dataclass(frozen=True)
class Answer:
    """A resposta final da IA."""

    text: str


def detect_image(content: bytes | None) -> str:
    """O tipo da imagem vem da assinatura do arquivo (JPEG, PNG, WebP ou GIF), nunca do que o cliente declarou."""
    if not content:
        raise ex.Invalid("Envie uma imagem.")
    if len(content) > MAX_IMAGE_BYTES:
        raise ex.Invalid(f"A imagem pode ter no máximo {MAX_IMAGE_BYTES // (1024 * 1024)} MB.")
    if content[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if content[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return "image/webp"
    if content[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    raise ex.Invalid("A imagem precisa ser JPEG, PNG, WebP ou GIF.")


def image_message(text: str, images: Sequence[bytes]) -> HumanMessage:
    """Mensagem da pessoa com imagens: o texto e cada imagem em base64 (o modelo precisa aceitar imagem)."""
    blocks: list[dict] = [{"type": "text", "text": text.strip() or "Describe this image."}]
    for image in images:
        url = f"data:{detect_image(image)};base64,{base64.b64encode(image).decode('ascii')}"
        blocks.append({"type": "image_url", "image_url": {"url": url}})
    return HumanMessage(content=blocks)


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
        self.tools: list = []  # ferramentas (LangChain) que a IA pode chamar em `converse`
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
        return await self._invoke(system_prompt, HumanMessage(content=user_input), len(user_input))

    async def respond_image(self, user_input: str, image: bytes, prompts: Sequence[str] = ()) -> str:
        """Pergunta à IA sobre uma imagem. O modelo precisa aceitar imagem (visão); senão a chamada falha com AiError."""
        content_type = detect_image(image)
        text = user_input.strip() or "Describe this image."
        url = f"data:{content_type};base64,{base64.b64encode(image).decode('ascii')}"
        message = HumanMessage(content=[{"type": "text", "text": text},
                                        {"type": "image_url", "image_url": {"url": url}}])
        system = join_prompts(*prompts) if prompts else ""
        log.info("Imagem para %s: %s, %d bytes", self.name, content_type, len(image))
        return await self._invoke(system, message, len(text))

    async def respond_file(self, user_input: str, file: bytes, file_name: str = "",
                           prompts: Sequence[str] = (), extractor: PdfDocxTextExtractor | None = None) -> str:
        """Pergunta à IA sobre um arquivo PDF ou DOCX: o texto é extraído e vai junto da mensagem (até
        MAX_FILE_CHARS). Sem texto no arquivo (PDF escaneado), levanta Unprocessable."""
        text = await read_file(file, extractor)
        message = f"{user_input.strip()}\n\nATTACHED_FILE{f' ({file_name.strip()})' if file_name.strip() else ''}:\n{text}"
        return await self.respond(message, prompts)

    def with_tools(self, tools: Sequence) -> "Agent":
        """Uma cópia do agente com essas ferramentas (o cliente do modelo é o mesmo). Serve para montar o agente de
        cada pedido com ferramentas que conhecem quem está falando."""
        clone = copy.copy(self)
        clone.tools = list(tools)
        return clone

    async def converse(self, system_prompt: str, history: Sequence[BaseMessage]) -> AsyncIterator[ToolCalled | Answer]:
        """Conversa com a IA a partir de uma lista de mensagens (o contexto, terminando na mensagem da pessoa). Se a
        IA pedir uma ferramenta, ela roda e o resultado volta para a IA, até a resposta final (no máximo MAX_TOOL_STEPS
        rodadas). Erro de uma ferramenta vai para a IA como texto, e a conversa continua. Se todas as ferramentas pedidas
        forem `return_direct` e derem certo, o resultado delas é a resposta."""
        messages: list[BaseMessage] = [SystemMessage(content=system_prompt)] if system_prompt.strip() else []
        messages.extend(history)
        by_name = {tool.name: tool for tool in self.tools}
        chat = self.chat.bind_tools(self.tools) if self.tools else self.chat
        for _ in range(MAX_TOOL_STEPS):
            reply = await self._call(chat, messages)
            calls = getattr(reply, "tool_calls", None) or []
            if not calls:
                yield Answer(self._content(reply))
                return
            messages.append(reply)
            direct: list[str] = []  # resultados que já são a resposta, sem voltar para a IA
            for call in calls:
                yield ToolCalled(call["name"])
                tool = by_name.get(call["name"])
                result = await self._run_tool(tool, call)
                if getattr(tool, "return_direct", False) and not result.startswith("Error:"):
                    direct.append(result)
                messages.append(ToolMessage(content=result, tool_call_id=call["id"]))
            if len(direct) == len(calls) and all(text.strip() for text in direct):
                log.info("%s: resposta direta da ferramenta", self.name)
                yield Answer("\n\n".join(dict.fromkeys(direct)))  # o mesmo aviso não se repete
                return
        log.warning("%s: limite de %d rodadas de ferramentas: pedindo a resposta final", self.name, MAX_TOOL_STEPS)
        yield Answer(self._content(await self._call(self.chat, messages)))

    async def _run_tool(self, tool, call: dict) -> str:
        if tool is None:
            log.warning("%s pediu a ferramenta %r, que não existe", self.name, call["name"])
            return f"Error: there is no tool named {call['name']}."
        try:
            return str(await tool.ainvoke(call["args"]))
        except Exception as e:  # noqa: BLE001 - a IA precisa saber que falhou, para responder sem a ferramenta
            log.warning("Ferramenta %s falhou: %r", call["name"], e)
            return f"Error: the tool {call['name']} failed ({str(e)[:MAX_ERROR_CHARS]})."

    async def _invoke(self, system_prompt: str, human: HumanMessage, size: int) -> str:
        messages = [human]
        if system_prompt.strip():
            messages.insert(0, SystemMessage(content=system_prompt))
        log.info("Chamando %s (%s): prompt de %d caracteres, mensagem de %d", self.name, self.model_name,
                 len(system_prompt), size)
        return self._content(await self._call(self.chat, messages))

    async def _call(self, chat, messages: Sequence[BaseMessage]):
        try:
            return await chat.ainvoke(list(messages))
        except Exception as e:  # noqa: BLE001 - qualquer falha do cliente vira AiError
            log.error("Falha ao chamar %s: %s %s", self.name, type(e).__name__, str(e)[:MAX_ERROR_CHARS])
            raise ex.AiError(f"Falha ao chamar {self.name}: {type(e).__name__} {str(e)[:MAX_ERROR_CHARS]}") from e

    def _content(self, reply) -> str:
        content = _text(reply.content)
        if not content.strip():
            log.error("Resposta vazia de %s", self.name)
            raise ex.AiError(f"Resposta vazia de {self.name}")
        log.info("Resposta de %s recebida (%d caracteres)", self.name, len(content))
        return content

    async def close(self) -> None:
        return None


async def read_file(file: bytes, extractor: PdfDocxTextExtractor | None = None) -> str:
    """O texto de um PDF ou DOCX, cortado em MAX_FILE_CHARS. Levanta Invalid (tipo) ou Unprocessable (sem texto)."""
    extractor = extractor or PdfDocxTextExtractor()
    type_ = extractor.detect(file)
    if type_ is None:
        raise ex.Invalid("O arquivo precisa ser PDF ou DOCX.")
    text = (await asyncio.to_thread(extractor.extract, file, type_)).strip()
    if not text:
        raise ex.Unprocessable("Não encontrei texto nesse arquivo. Se for um PDF escaneado, envie outro.")
    return text[:MAX_FILE_CHARS] + (FILE_CUT_NOTE if len(text) > MAX_FILE_CHARS else "")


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

    def with_tools(self, tools: Sequence) -> "FixedAgent":
        return self

    async def converse(self, system_prompt: str, history: Sequence[BaseMessage]) -> AsyncIterator[ToolCalled | Answer]:
        yield Answer(FIXED_CHAT_RESPONSE)

    async def respond_image(self, user_input: str, image: bytes, prompts: Sequence[str] = ()) -> str:
        detect_image(image)
        return FIXED_RESPONSE

    async def respond_file(self, user_input: str, file: bytes, file_name: str = "",
                           prompts: Sequence[str] = (), extractor=None) -> str:
        await read_file(file, extractor)
        return FIXED_RESPONSE

    async def close(self) -> None:
        return None


class DisabledAgent:
    """Nenhuma IA configurada: a aplicação sobe, mas cada chamada falha com ServiceUnavailable."""

    name = "none"

    async def respond(self, user_input: str, prompts: Sequence[str] = ()) -> str:
        return await self.complete("", user_input)

    def with_tools(self, tools: Sequence) -> "DisabledAgent":
        return self

    async def converse(self, system_prompt: str, history: Sequence[BaseMessage]) -> AsyncIterator[ToolCalled | Answer]:
        await self.complete("", "x")  # falha com ServiceUnavailable
        yield Answer("")

    async def respond_image(self, user_input: str, image: bytes, prompts: Sequence[str] = ()) -> str:
        return await self.complete("", user_input)

    async def respond_file(self, user_input: str, file: bytes, file_name: str = "",
                           prompts: Sequence[str] = (), extractor=None) -> str:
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
