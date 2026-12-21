"""Os consumers do projeto: um por tópico, cada um com o serviço que trata a mensagem."""

from __future__ import annotations

import asyncio

from config.settings import Settings
from logs import log as _log
from topics import KafkaTopics

from .consumer import TopicConsumer
from .messages import parse_analysis, parse_email, parse_resume_vector, parse_search, parse_vacancy_vector

log = _log.getChild("consumers.manage")

ANALYSIS_RETRIES = 3
EMAIL_RETRIES = 2
VECTOR_RETRIES = 3
SEARCH_RETRIES = 3


class ConsumerManager:
    """Monta os cinco consumers (análise, e-mail, vagas e currículos no Qdrant e histórico de buscas) e roda todos juntos.

    analyze: AnalyzeResumeService · deliver_email: DeliverEmailService · vacancy_vector: VacancyVectorService ·
    resume_indexing: ResumeIndexingService · save_search: SaveSearchService · publisher: tem `send(topic, key, payload, partition)`.
    """

    def __init__(self, settings: Settings, analyze, deliver_email, vacancy_vector, resume_indexing,
                 save_search, dead_letter_aside, publisher):
        topics = KafkaTopics.from_settings(settings)
        self.topics = topics

        async def on_analysis(payload: str) -> None:
            await analyze.execute(parse_analysis(payload))

        async def on_email(payload: str) -> None:
            await deliver_email.execute(parse_email(payload))

        async def on_vacancy_vector(payload: str) -> None:
            action, vacancy_id = parse_vacancy_vector(payload)
            await vacancy_vector.execute(action, vacancy_id)

        async def on_resume_vector(payload: str) -> None:
            action, saved_resume_id = parse_resume_vector(payload)
            await resume_indexing.execute(action, saved_resume_id)

        async def on_search(payload: str) -> None:
            await save_search.execute(*parse_search(payload))

        def build(topic: str, group: str, retries: int, handler) -> TopicConsumer:
            return TopicConsumer(settings, topic, group, retries, handler, dead_letter_aside, publisher, topics)

        self.consumers = [
            build(topics.analysis, topics.analysis_group, ANALYSIS_RETRIES, on_analysis),
            build(topics.email, topics.email_group, EMAIL_RETRIES, on_email),
            build(topics.vector, topics.vector_group, VECTOR_RETRIES, on_vacancy_vector),
            build(topics.resume_vector, topics.resume_vector_group, VECTOR_RETRIES, on_resume_vector),
            build(topics.search, topics.search_group, SEARCH_RETRIES, on_search),
        ]
        self._tasks: list[asyncio.Task] = []

    def start(self) -> None:
        """Sobe cada consumer em sua própria tarefa."""
        self._tasks = [asyncio.create_task(c.run(), name=f"consumer-{c.topic}") for c in self.consumers]
        log.info("Consumers no ar: %s", ", ".join(c.topic for c in self.consumers))

    async def run(self) -> None:
        """Roda até ser cancelado (ou até um consumer terminar)."""
        self.start()
        try:
            await asyncio.gather(*self._tasks)
        finally:
            await self.stop()

    async def stop(self) -> None:
        for consumer in self.consumers:
            consumer.stop()
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []
        log.info("Consumers parados")
