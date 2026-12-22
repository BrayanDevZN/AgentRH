"""O que cada serviço publica. O corpo de cada mensagem é o que `consumers.messages` lê."""

from __future__ import annotations

import base64
import json

import exceptions as ex
from logs import log as _log
from topics import KafkaTopics
from utils.sender import EmailMessage

from .kafka import KafkaProducer

log = _log.getChild("producer.publishers")

VECTOR_ACTIONS = ("upsert", "delete")


class ResumeAnalysisPublisher:
    """Pede a análise de uma candidatura."""

    def __init__(self, producer: KafkaProducer, topics: KafkaTopics):
        self.producer, self.topics = producer, topics

    async def publish(self, resume_id: int) -> None:
        await self.producer.send(self.topics.analysis, str(resume_id), json.dumps({"resumeId": resume_id}))


class EmailPublisher:
    """Pede o envio de um e-mail. A chave é a candidatura (os e-mails dela ficam em ordem); sem candidatura, sem chave."""

    def __init__(self, producer: KafkaProducer, topics: KafkaTopics):
        self.producer, self.topics = producer, topics

    async def publish(self, resume_id: int | None, message: EmailMessage) -> None:
        payload = {"resumeId": resume_id, "to": message.to, "subject": message.subject, "content": message.content,
                   "type": message.type}
        if message.image:
            payload["image"] = base64.b64encode(message.image).decode("ascii")
            payload["imageType"] = message.image_type
        await self.producer.send(self.topics.email, None if resume_id is None else str(resume_id),
                                 json.dumps(payload))


class _VectorPublisher:
    topic_attr = ""
    id_field = ""
    what = ""

    def __init__(self, producer: KafkaProducer, topics: KafkaTopics):
        self.producer, self.topics = producer, topics

    async def publish(self, action: str, item_id: int) -> None:
        if action not in VECTOR_ACTIONS:
            log.warning("Ação de índice inválida: %s", action)
            raise ex.Invalid(f"Ação inválida: {action}")
        await self.producer.send(getattr(self.topics, self.topic_attr), str(item_id),
                                 json.dumps({"action": action, self.id_field: item_id}))


class VacancyVectorPublisher(_VectorPublisher):
    """Pede para criar/atualizar (`upsert`) ou apagar (`delete`) a vaga no Qdrant. A chave é o id da vaga: os eventos da
    mesma vaga ficam na mesma partição, em ordem."""

    topic_attr, id_field = "vector", "vacancyId"


class ResumeVectorPublisher(_VectorPublisher):
    """Pede para indexar (`upsert`) ou apagar (`delete`) um currículo salvo no Qdrant. A chave é o id do currículo."""

    topic_attr, id_field = "resume_vector", "savedResumeId"


class SearchPublisher:
    """Pede para gravar uma busca terminada, com todos os itens. A chave é o usuário."""

    def __init__(self, producer: KafkaProducer, topics: KafkaTopics):
        self.producer, self.topics = producer, topics

    async def publish(self, user_id: int, type_: str, source_id: int, items: list[dict]) -> None:
        await self.producer.send(self.topics.search, str(user_id),
                                 json.dumps({"userId": user_id, "type": type_, "sourceId": source_id, "items": items}))


class ChatVectorPublisher(_VectorPublisher):
    """Pede para indexar (`upsert`) ou apagar (`delete`) uma troca do assistente no Qdrant. A chave é o id da troca."""

    topic_attr, id_field = "chat_vector", "chatId"


class ChatPublisher:
    """Pede para gravar uma troca do assistente (a mensagem da pessoa e a resposta). A chave é a conversa: as trocas
    dela ficam na mesma partição, em ordem."""

    def __init__(self, producer: KafkaProducer, topics: KafkaTopics):
        self.producer, self.topics = producer, topics

    async def publish(self, conversation_id: int, user_id: int, user_message: str, assistant_message: str,
                      type_: str = "text", file_ids: list[int] | None = None,
                      resumes: list[dict] | None = None) -> None:
        await self.producer.send(self.topics.chat, str(conversation_id), json.dumps({
            "conversationId": conversation_id, "userId": user_id, "type": type_, "user": user_message,
            "assistant": assistant_message, "fileIds": file_ids or [], "resumes": resumes or []}))
