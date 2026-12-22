"""O assistente: conversas (cada uma com o seu nome), anexos e a resposta da IA com ferramentas.

A cada mensagem: a IA recebe o prompt do assistente, a lista dos arquivos da conversa (só nomes), a janela das últimas
5 trocas (Redis) e a mensagem atual. O que passa disso ela busca com as ferramentas `search_memory` (Qdrant) e
`read_file` (banco). Quando a resposta termina, a troca entra na janela e vai para o Kafka (banco e Qdrant)."""

from __future__ import annotations

import asyncio
import os
from collections.abc import AsyncIterator
from dataclasses import dataclass

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

import exceptions as ex
from agent import ToolCalled, detect_image, image_message, join_prompts
from logs import log as _log
from repository.database.models import Chat, ChatFile, ChatType, Conversation, User

from utils.audio import MAX_AUDIO_BYTES, detect_audio

from . import rules
from .forms import QuestionForms
from .application_actions import run_application_action
from .results import ResultMemory
from .resume_actions import run_resume_action
from .vacancy_actions import run_vacancy_action
from .subagents import application_agent_tool, resume_agent_tool, vacancy_agent_tool
from .tools import app_help_tool, ask_user_tool, read_file_tool, read_results_tool, search_memory_tool
from .tools.ask import INTRO as CARD_INTRO

log = _log.getChild("service.assistant")

DEFAULT_NAME = "Nova conversa"
MAX_CONVERSATIONS = 50
MAX_FILE_BYTES = 10 * 1024 * 1024
MAX_STORED_TEXT = 200_000  # do texto extraído de cada arquivo
INLINE_FILE_CHARS = 20_000  # do arquivo anexado na mensagem atual, isto vai direto para a IA
MAX_IMAGES = 2  # imagens (da mensagem atual e da janela) que vão em base64 por resposta
FILES_LISTED = 30
CARD_ANSWERED = ("\n\nTHE USER HAS JUST ANSWERED YOUR CARD. Do now what was asked, with what you have: do not ask anything "
                 "else. Leave out the sections with no answer.")
RATE_PER_MINUTE = 20
TITLE_CHARS = 60


@dataclass
class Turn:
    """Uma mensagem já conferida, antes de a IA responder."""

    conversation: Conversation
    text: str
    type: ChatType = ChatType.TEXT
    file: ChatFile | None = None
    image: bytes | None = None  # os bytes da imagem da mensagem atual (vão em base64 para a IA)
    transcript: str | None = None  # o que a pessoa disse, quando a mensagem é um áudio

    @property
    def stored(self) -> str:
        """O que fica na troca: o texto da pessoa e só o nome do anexo, nunca o conteúdo. No áudio, a transcrição vale
        como o que a pessoa disse e fica junto do texto."""
        if self.file is None:
            return self.text
        if self.transcript is not None:
            return f"{self.text}\n{self.transcript}\n[áudio: {self.file.file_name}]".strip()
        kind = "imagem" if self.file.type == ChatType.IMAGE else "arquivo"
        return f"{self.text}\n[{kind}: {self.file.file_name}]".strip()


def _file_name(raw: str | None) -> str:
    name = os.path.basename((raw or "").replace("\\", "/")).strip()
    return (name or "arquivo")[:255]


class AssistantService:
    def __init__(self, conversation_aside, chat_aside, file_aside, window, store, agent, publisher, cache, extractor,
                 transcriber, saved_resumes=None, pending=None,
                 vacancies=None, vacancy_store=None, applications=None):
        self.conversations, self.chats, self.files = conversation_aside, chat_aside, file_aside
        self.window, self.store, self.agent, self.publisher = window, store, agent, publisher
        self.cache, self.extractor, self.transcriber = cache, extractor, transcriber
        self.saved_resumes, self.pending = saved_resumes, pending
        self.forms = QuestionForms(cache)
        self.results = ResultMemory(cache)
        self.vacancies, self.vacancy_store = vacancies, vacancy_store
        self.applications = applications

    # ---------------------------------------------------------------- conversas
    async def _own(self, actor: User, conversation_id: int) -> Conversation:
        conversation = await self.conversations.find_by_id(conversation_id)
        if conversation is None or conversation.user_id != actor.id:
            raise ex.NotFound("Conversa não encontrada.")
        return conversation

    async def list(self, actor: User) -> list[Conversation]:
        return await self.conversations.find_by_user(actor.id)

    async def create(self, actor: User, name: str | None = None) -> Conversation:
        if len(await self.conversations.find_by_user(actor.id)) >= MAX_CONVERSATIONS:
            raise ex.Conflict(f"Você pode ter no máximo {MAX_CONVERSATIONS} conversas. Apague alguma para criar outra.")
        clean = rules.conversation_name(name) if name and name.strip() else DEFAULT_NAME
        created = await self.conversations.create(Conversation(user_id=actor.id, name=clean))
        log.info("Conversa %s criada por %s", created.id, actor.email)
        return created

    async def rename(self, actor: User, conversation_id: int, name: str | None) -> Conversation:
        conversation = await self._own(actor, conversation_id)
        await self.conversations.rename(conversation_id, rules.conversation_name(name))
        return await self._own(actor, conversation.id)

    async def delete(self, actor: User, conversation_id: int) -> None:
        """Apaga a conversa, as trocas e os arquivos (cascata no banco), a janela e a memória no Qdrant."""
        await self._own(actor, conversation_id)
        await self.conversations.delete_by_id(conversation_id)
        await self.window.clear(conversation_id)
        await self.results.clear(conversation_id)
        try:
            await self.store.delete_conversation(conversation_id)
        except Exception as e:  # noqa: BLE001 - o reconcile do consumer tira o que sobrar
            log.warning("Conversa %s apagada, mas o Qdrant falhou: %r", conversation_id, e)
        log.info("Conversa %s apagada por %s", conversation_id, actor.email)

    async def history(self, actor: User, conversation_id: int) -> list[tuple[Chat, list[ChatFile]]]:
        await self._own(actor, conversation_id)
        files: dict[int, list[ChatFile]] = {}
        for file in await self.files.find_by_conversation(conversation_id):
            if file.chat_id is not None:
                files.setdefault(file.chat_id, []).append(file)
        return [(chat, files.get(chat.id, [])) for chat in await self.chats.find_by_conversation(conversation_id)]

    async def file(self, actor: User, file_id: int) -> ChatFile:
        """O arquivo com os bytes, se for de uma conversa da pessoa."""
        found = await self.files.find_content(file_id)
        if found is None:
            raise ex.NotFound("Arquivo não encontrado.")
        await self._own(actor, found.conversation_id)
        return found

    # ---------------------------------------------------------------- mensagem
    async def prepare(self, actor: User, conversation_id: int, text: str | None,
                      upload: tuple[bytes, str] | None = None) -> Turn:
        """Tudo o que pode falhar com um status HTTP, antes de o stream começar: a conversa, o limite de uso, o texto e
        o anexo (que já é gravado, para a IA poder lê-lo)."""
        conversation = await self._own(actor, conversation_id)
        clean = rules.chat_message(text)
        if not clean and not upload:
            raise ex.Invalid("Escreva uma mensagem ou anexe um arquivo.")
        await self.cache.check_rate_limit(f"assistant:{actor.id}", RATE_PER_MINUTE)
        if upload is None:
            return Turn(conversation, clean)
        file = await self._save_file(conversation_id, *upload)
        if file.type == ChatType.AUDIO:
            return Turn(conversation, clean, file.type, file, transcript=file.text)
        return Turn(conversation, clean, file.type, file, upload[0] if file.type == ChatType.IMAGE else None)

    async def _save_file(self, conversation_id: int, content: bytes, name: str | None) -> ChatFile:
        if not content:
            raise ex.Invalid("O arquivo está vazio.")
        if (audio_type := detect_audio(content)) is not None:
            return await self._save_audio(conversation_id, content, name, audio_type)
        document = self.extractor.detect(content)
        if document is not None:
            if len(content) > MAX_FILE_BYTES:
                raise ex.Invalid(f"O arquivo pode ter no máximo {MAX_FILE_BYTES // (1024 * 1024)} MB.")
            text = (await asyncio.to_thread(self.extractor.extract, content, document)).strip()
            file = ChatFile(conversation_id=conversation_id, type=ChatType.FILE, file_name=_file_name(name),
                            content_type=document.content_type, content=content, text=text[:MAX_STORED_TEXT] or None)
        else:
            try:
                content_type = detect_image(content)
            except ex.Invalid:
                raise ex.Invalid("Envie um PDF, um DOCX, uma imagem (JPEG, PNG, WebP ou GIF) ou um áudio.") from None
            file = ChatFile(conversation_id=conversation_id, type=ChatType.IMAGE, file_name=_file_name(name),
                            content_type=content_type, content=content)
        return await self.files.create(file)

    async def _save_audio(self, conversation_id: int, content: bytes, name: str | None, content_type: str) -> ChatFile:
        """Transcreve o áudio antes de gravar: se falhar ou não tiver fala, nada fica solto. O texto falado vai em
        `text`, então a tool `read_file` também o lê."""
        if len(content) > MAX_AUDIO_BYTES:
            raise ex.Invalid(f"O áudio pode ter no máximo {MAX_AUDIO_BYTES // (1024 * 1024)} MB.")
        file_name = _file_name(name)
        text = (await self.transcriber.transcribe(content, file_name, content_type)).strip()
        if not text:
            raise ex.Unprocessable("Não consegui entender nenhuma fala nesse áudio. Tente gravar de novo.")
        return await self.files.create(ChatFile(conversation_id=conversation_id, type=ChatType.AUDIO,
                                                file_name=file_name, content_type=content_type, content=content,
                                                text=text[:MAX_STORED_TEXT]))

    async def stream(self, actor: User, turn: Turn) -> AsyncIterator[dict]:
        """Eventos: `tool` (a IA usou uma ferramenta), `renamed` (a conversa ganhou nome), `answer` (com a transcrição, se a
        mensagem foi um áudio) e `done`."""
        conversation = turn.conversation
        window = await self.window.get(conversation.id)
        tools = [search_memory_tool(self.store, actor.id, conversation.id, window),
                 read_file_tool(self.files, conversation.id)]
        seen: list[dict] = []  # id e resumo do que as ferramentas trouxeram nesta resposta
        changed: list[dict] = []  # currículos criados ou atualizados nesta resposta
        form: list[dict] = []  # o cartão de perguntas desta resposta
        answered = bool(window) and window[-1]["assistant"] == CARD_INTRO  # nunca dois cartões seguidos
        if self.saved_resumes is not None and self.pending is not None:
            await self.forms.clear(conversation.id)
            tools.append(read_results_tool(self.results, conversation.id))
            if not answered:
                tools.append(ask_user_tool(form))
            await self.pending.take(conversation.id)  # uma mensagem nova descarta o pedido que ficou sem resposta
            tools.append(app_help_tool(actor, self.vacancies.access if self.vacancies else None, changed))
            requested: list[dict] = []  # pedidos de permissão dos subagentes nesta resposta
            tools.append(resume_agent_tool(self.agent, self.saved_resumes, self.pending, actor, conversation.id,
                                           changed, turn.text or turn.transcript or "",
                                           None if answered else form, requested, seen))
            if self.vacancies is not None:
                tools.append(vacancy_agent_tool(self.agent, self.vacancies, self.vacancy_store, self.pending, actor,
                                                conversation.id, requested, turn.text or turn.transcript or "",
                                                None if answered else form,
                                                # a empresa pode ter sido dita na mensagem anterior (antes do cartão)
                                                " ".join([window[-1]["user"] if window else "",
                                                          turn.text or turn.transcript or ""]),
                                                changed, seen))
            if self.vacancies is not None and self.applications is not None:
                tools.append(application_agent_tool(
                    self.agent, self.applications, self.vacancies, self.vacancy_store, self.saved_resumes,
                    self.pending, actor, conversation.id, requested, turn.text or turn.transcript or "",
                    None if answered else form,
                    " ".join([window[-1]["user"] if window else "", turn.text or turn.transcript or ""]), seen))
        system = await self._system(conversation.id) + (CARD_ANSWERED if answered else "")
        history = await self._history(window, reserved=1 if turn.image else 0)
        answer = None
        try:
            async for event in self.agent.with_tools(tools).converse(system, [*history, self._current(turn)]):
                if isinstance(event, ToolCalled):
                    yield {"type": "tool", "name": event.name}
                else:
                    answer = event.text
        except Exception:
            await self._discard(turn.file)  # sem resposta, o anexo não fica solto
            raise

        await self.results.add(conversation.id, seen)
        if form:
            await self.forms.put(conversation.id, form)
        info = [{"id": turn.file.id, "name": turn.file.file_name, "type": turn.file.type.value}] if turn.file else []
        first = not window and await self.chats.count_by_conversation(conversation.id) == 0
        await self.window.push(conversation.id, turn.stored, answer, info)
        try:
            await self.publisher.publish(conversation.id, actor.id, turn.stored, answer, turn.type.value,
                                         [turn.file.id] if turn.file else [],
                                         **({"resumes": changed} if changed else {}))
        except Exception as e:  # noqa: BLE001 - a resposta já foi dada; fica só na janela
            log.error("Troca da conversa %s não foi para o Kafka: %r", conversation.id, e)
        if first and conversation.name == DEFAULT_NAME:
            title = " ".join((turn.text or turn.transcript or turn.file.file_name).split())[:TITLE_CHARS]
            await self.conversations.rename(conversation.id, title)
            yield {"type": "renamed", "id": conversation.id, "name": title}
        yield {"type": "answer", "text": answer, "file": info[0] if info else None, "transcript": turn.transcript,
               "resumes": changed, "permissions": await self._permissions(conversation.id), "form": form}
        yield {"type": "done"}

    # ---------------------------------------------------------------- permissão
    async def _permissions(self, conversation_id: int) -> list[dict]:
        actions = await self.pending.peek(conversation_id) if self.pending is not None else []
        return [{"id": a["id"], "message": a["message"]} for a in actions]

    async def permissions(self, actor: User, conversation_id: int) -> list[dict]:
        """Os pedidos esperando resposta (para a tela mostrar de novo depois de recarregar)."""
        await self._own(actor, conversation_id)
        return await self._permissions(conversation_id)

    async def decide(self, actor: User, conversation_id: int, permission_id: str | None, allow: bool) -> dict:
        """O clique em Permitir ou Não permitir; sem `permission_id`, vale para todos. Executa sem passar pela IA e
        registra a troca na conversa."""
        await self._own(actor, conversation_id)
        waiting = await self.pending.take(conversation_id)
        chosen = [a for a in waiting if permission_id is None or a["id"] == permission_id]
        rest = [a for a in waiting if a not in chosen]
        if rest:
            await self.pending.put(conversation_id, rest)
        if not chosen:
            log.warning("Conversa %s: resposta a um pedido que não está mais esperando", conversation_id)
            raise ex.Conflict("Esse pedido expirou. Peça a alteração de novo.")

        lines: list[str] = []
        changed: list[dict] = []
        for action in chosen:
            if not allow:
                lines.append(f"Não alterei: {action['message']}")
                continue
            try:
                if action.get("domain") == "application":
                    text, resumes = await run_application_action(self.applications, actor, action)
                elif action.get("domain") == "vacancy":
                    text, resumes = await run_vacancy_action(self.vacancies, actor, action)
                else:
                    text, resumes = await run_resume_action(self.saved_resumes, actor, action)
                lines.append(text)
                changed.extend(resumes)
            except ex.AppException as e:  # uma que falha não impede as outras
                log.warning("Conversa %s: %s de %s falhou: %s", conversation_id, action["action"], action["title"],
                            e.message)
                lines.append(f"Não consegui alterar **{action['title']}**: {e.message}")
        answer = "\n\n".join(lines)
        user = ("Permitir" if allow else "Não permitir") + (" todos" if len(chosen) > 1 else "")
        log.info("Conversa %s: %s %s %d ação(ões)", conversation_id, actor.email,
                 "permitiu" if allow else "recusou", len(chosen))
        await self.window.push(conversation_id, user, answer, [])
        try:
            await self.publisher.publish(conversation_id, actor.id, user, answer, ChatType.TEXT.value, [],
                                         **({"resumes": changed} if changed else {}))
        except Exception as e:  # noqa: BLE001 - a ação já foi feita; fica só na janela
            log.error("Permissão da conversa %s não foi para o Kafka: %r", conversation_id, e)
        return {"user": user, "assistant": answer, "resumes": changed,
                "permissions": await self._permissions(conversation_id)}

    async def form(self, actor: User, conversation_id: int) -> list[dict]:
        """O cartão de perguntas esperando resposta."""
        await self._own(actor, conversation_id)
        return await self.forms.get(conversation_id)

    # ---------------------------------------------------------------- contexto
    async def _system(self, conversation_id: int) -> str:
        system = join_prompts("assistant")
        files = (await self.files.find_by_conversation(conversation_id))[-FILES_LISTED:]
        if files:
            listed = "\n".join(f"- id={f.id} name={f.file_name} type={f.type.value}" for f in files)
            system += f"\n\nFILES_IN_THIS_CONVERSATION:\n{listed}"
        return system

    async def _history(self, window: list[dict], reserved: int) -> list[BaseMessage]:
        """A janela como mensagens. As imagens mais recentes (até MAX_IMAGES, contando a da mensagem atual) voltam em
        base64; as outras ficam só com a marca no texto."""
        budget = max(0, MAX_IMAGES - reserved)
        allowed: set[int] = set()
        for entry in reversed(window):
            for file in entry.get("files") or []:
                if file.get("type") == ChatType.IMAGE.value and len(allowed) < budget:
                    allowed.add(file["id"])
        messages: list[BaseMessage] = []
        for entry in window:
            images = []
            for file in entry.get("files") or []:
                if file["id"] in allowed and (found := await self.files.find_content(file["id"])) is not None:
                    images.append(found.content)
            messages.append(image_message(entry["user"], images) if images else HumanMessage(content=entry["user"]))
            messages.append(AIMessage(content=entry["assistant"]))
        return messages

    @staticmethod
    def _current(turn: Turn) -> HumanMessage:
        """A mensagem atual. Um arquivo anexado nela vai direto para a IA (até INLINE_FILE_CHARS); nas próximas
        mensagens ela só o lê com a tool."""
        if turn.file is None:
            return HumanMessage(content=turn.text)
        if turn.transcript is not None:
            spoken = f"VOICE_MESSAGE (the user said this aloud, transcribed; id={turn.file.id}):\n{turn.transcript}"
            return HumanMessage(content=f"{turn.text}\n\n{spoken}".strip())
        if turn.image:
            return image_message(turn.text or "The user attached this image.", [turn.image])
        text, file = turn.text or "The user attached this file.", turn.file
        if not file.text:
            return HumanMessage(content=f"{text}\n\nATTACHED_FILE (id={file.id}, {file.file_name}): it has no readable "
                                        "text (it may be a scanned PDF).")
        body = file.text[:INLINE_FILE_CHARS]
        cut = (f"\n[the file is longer: read the rest with read_file(file_id={file.id}, offset={INLINE_FILE_CHARS})]"
               if len(file.text) > INLINE_FILE_CHARS else "")
        return HumanMessage(content=f"{text}\n\nATTACHED_FILE (id={file.id}, {file.file_name}):\n{body}{cut}")

    async def _discard(self, file: ChatFile | None) -> None:
        if file is None:
            return
        try:
            await self.files.delete_by_id(file.id)
        except Exception as e:  # noqa: BLE001
            log.warning("Não foi possível apagar o anexo %s depois da falha: %r", file.id, e)
