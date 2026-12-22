"""Mantém no Qdrant as vagas e os currículos salvos. Quem muda o dado só avisa (`Indexing`, em segundo plano, pelo
Kafka); o consumer faz o trabalho (`VacancyVectorService` e `ResumeIndexingService`)."""

from __future__ import annotations

import asyncio
import json

from logs import log as _log

from repository.database.models import Chat, ChatType

from . import stages as stages_mod
from .recommendation import chunks

log = _log.getChild("service.indexing")
MAX_CONTENT_CHARS = 20_000


class Indexing:
    """Pede, sem esperar, para o consumer criar/atualizar/apagar o item no Qdrant. Se o aviso falhar, o dado continua
    salvo e o consumer acerta a diferença na próxima vez que subir (`reconcile`)."""

    def __init__(self, publisher, label: str = "item"):
        self.publisher, self.label = publisher, label
        self._background: set[asyncio.Task] = set()

    def upsert(self, item_id: int) -> None:
        self._enqueue("upsert", item_id)

    def remove(self, item_id: int) -> None:
        self._enqueue("delete", item_id)

    def _enqueue(self, action: str, item_id: int) -> None:
        async def publish():
            try:
                await self.publisher.publish(action, item_id)
            except Exception as e:  # noqa: BLE001
                log.warning("%s %s: não foi possível avisar o Qdrant (%s): %r", self.label, item_id, action, e)

        task = asyncio.get_running_loop().create_task(publish())
        self._background.add(task)
        task.add_done_callback(self._background.discard)


class VacancyVectorService:
    """O que o consumer faz com cada aviso de vaga."""

    def __init__(self, vacancy_aside, vacancy_vector_store, company_aside=None, location_aside=None):
        self.vacancies, self.store, self.companies = vacancy_aside, vacancy_vector_store, company_aside
        self.locations = location_aside

    async def _payload(self, vacancy) -> dict:
        """Os dados da vaga que vão com o ponto, para filtrar. As preferências ficam de fora: são internas."""
        company = None
        if self.companies is not None and vacancy.company_id is not None:
            company = await self.companies.find_by_id(vacancy.company_id)
        place = await self.locations.find_by_vacancy(vacancy.id) if self.locations is not None else None
        iso = lambda d: d.isoformat() if d else None  # noqa: E731
        return {"requirements": vacancy.requirements, "responsibilities": vacancy.responsibilities,
                "niche": vacancy.niche or (company.niche if company else None),
                "work_model": vacancy.work_model.value if vacancy.work_model else None,
                "state": place.state if place else None, "city": place.city if place else None,
                "ibge_id": place.ibge_id if place else None, "neighborhood": place.neighborhood if place else None,
                "street": place.street if place else None, "number": place.number if place else None,
                "zip_code": place.zip_code if place else None, "complement": place.complement if place else None,
                "company_id": vacancy.company_id, "stages": list(stages_mod.parse(vacancy.stages)),
                "expires_at": iso(vacancy.expires_at), "created_at": iso(vacancy.created_at)}

    async def execute(self, action: str, vacancy_id: int) -> None:
        if action == "delete":
            await self.store.delete(vacancy_id)
            return
        vacancy = await self.vacancies.find_by_id(vacancy_id)
        if vacancy is None:  # foi apagada antes do aviso chegar
            log.info("Vaga %s não existe mais: removida do índice", vacancy_id)
            await self.store.delete(vacancy_id)
            return
        await self.store.upsert(vacancy.id, vacancy.name, vacancy.description, await self._payload(vacancy))

    async def reconcile(self) -> tuple[int, int]:
        """Põe no Qdrant as vagas que faltam (ou que estão com o payload de versão antiga) e tira as que não existem
        mais. Devolve (adicionadas, removidas)."""
        existing = {v.id: v for v in await self.vacancies.find_all()}
        indexed = await self.store.ids()
        todo = (existing.keys() - indexed) | (existing.keys() & await self.store.outdated())
        for vacancy_id in sorted(todo):
            vacancy = existing[vacancy_id]
            await self.store.upsert(vacancy.id, vacancy.name, vacancy.description, await self._payload(vacancy))
        for vacancy_id in sorted(indexed - existing.keys()):
            await self.store.delete(vacancy_id)
        added, removed = len(todo), len(indexed - existing.keys())
        log.info("Vagas reconciliadas com o Qdrant: +%d, -%d", added, removed)
        return added, removed


class ResumeIndexingService:
    """O que o consumer faz com cada aviso de currículo salvo."""

    def __init__(self, saved_resume_aside, extractor, resume_vector_store):
        self.saved, self.extractor, self.store = saved_resume_aside, extractor, resume_vector_store

    async def execute(self, action: str, saved_resume_id: int) -> None:
        if action == "delete":
            await self.store.delete(saved_resume_id)
            return
        saved = await self.saved.find_by_id(saved_resume_id)
        file = await self.saved.find_file(saved_resume_id) if saved else None
        if saved is None or file is None:  # apagado antes do aviso chegar
            await self.store.delete(saved_resume_id)
            return
        text = await asyncio.to_thread(self._text, file[0])
        if not text:
            log.warning("Currículo salvo %s sem texto legível: fora da busca", saved_resume_id)
            await self.store.delete(saved_resume_id)
            return
        await self.store.upsert(saved.id, saved.user_id, text[:MAX_CONTENT_CHARS], chunks(text))

    def _text(self, content: bytes) -> str:
        type_ = self.extractor.detect(content)
        if type_ is None:
            return ""
        try:
            return self.extractor.extract(content, type_).strip()
        except Exception as e:  # noqa: BLE001 - arquivo ilegível não derruba o job
            log.warning("Currículo salvo ilegível: %r", e)
            return ""

    async def reconcile(self) -> tuple[int, int]:
        """Indexa os currículos que faltam e tira do Qdrant os que não existem mais. Devolve (adicionados, removidos)."""
        existing, indexed = await self.saved.all_ids(), await self.store.ids()
        for saved_id in sorted(existing - indexed):
            await self.execute("upsert", saved_id)
        for saved_id in sorted(indexed - existing):
            await self.store.delete(saved_id)
        added, removed = len(existing - indexed), len(indexed - existing)
        log.info("Currículos reconciliados com o Qdrant: +%d, -%d", added, removed)
        return added, removed


class SaveChatService:
    """O que o consumer faz com cada troca do assistente: grava no banco e pede a indexação no Qdrant. O pedido de
    indexação não derruba a gravação (repetir a mensagem duplicaria a troca): se falhar, o `reconcile` acerta."""

    def __init__(self, conversation_aside, chat_aside, indexing, file_aside=None):
        self.conversations, self.chats, self.indexing = conversation_aside, chat_aside, indexing
        self.files = file_aside

    async def execute(self, conversation_id: int, user_id: int, user_message: str, assistant_message: str,
                      type_: ChatType = ChatType.TEXT, file_ids: list[int] | None = None,
                      resumes: list[dict] | None = None) -> None:
        conversation = await self.conversations.find_by_id(conversation_id)
        if conversation is None or conversation.user_id != user_id:  # apagada antes de a mensagem chegar
            log.warning("Troca descartada: a conversa %s não existe ou não é do usuário %s", conversation_id, user_id)
            return
        chat = await self.chats.create(Chat(conversation_id=conversation_id, type=type_, user_message=user_message,
                                            assistant_message=assistant_message,
                                            resumes=json.dumps(resumes, ensure_ascii=False) if resumes else None))
        if file_ids and self.files is not None:
            await self.files.attach(file_ids, conversation_id, chat.id)
        self.indexing.upsert(chat.id)
        log.info("Troca %s gravada na conversa %s", chat.id, conversation_id)


class ChatVectorService:
    """O que o consumer faz com cada aviso de troca: indexa ou remove no Qdrant."""

    def __init__(self, chat_aside, conversation_aside, chat_vector_store, file_aside=None):
        self.chats, self.conversations, self.store = chat_aside, conversation_aside, chat_vector_store
        self.files = file_aside

    async def execute(self, action: str, chat_id: int) -> None:
        if action == "delete":
            await self.store.delete(chat_id)
            return
        chat = await self.chats.find_by_id(chat_id)
        conversation = await self.conversations.find_by_id(chat.conversation_id) if chat else None
        if chat is None or conversation is None:  # apagada antes do aviso chegar
            log.info("Troca %s não existe mais: removida do índice", chat_id)
            await self.store.delete(chat_id)
            return
        files = await self.files.find_by_chat(chat.id) if self.files is not None else []
        await self.store.upsert(chat.id, chat.conversation_id, conversation.user_id, chat.user_message,
                                chat.assistant_message, chat.type.value,
                                [{"id": f.id, "name": f.file_name, "type": f.type.value, "text": (f.text or "")}
                                 for f in files])

    async def reconcile(self) -> tuple[int, int]:
        """Põe no Qdrant as trocas que faltam e tira as que não existem mais. Devolve (adicionadas, removidas)."""
        existing, indexed = await self.chats.find_ids(), await self.store.ids()
        missing = sorted(existing - indexed)
        for start in range(0, len(missing), 100):
            for chat in await self.chats.find_by_ids(missing[start:start + 100]):
                await self.execute("upsert", chat.id)
        for chat_id in sorted(indexed - existing):
            await self.store.delete(chat_id)
        log.info("Trocas reconciliadas com o Qdrant: +%d, -%d", len(missing), len(indexed - existing))
        return len(missing), len(indexed - existing)
