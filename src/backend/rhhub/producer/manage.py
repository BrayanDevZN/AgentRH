"""Junta o produtor e os publishers que os serviços usam."""

from __future__ import annotations

from config.settings import Settings
from logs import log as _log
from topics import KafkaTopics

from .kafka import KafkaProducer
from .publishers import (ChatPublisher, ChatVectorPublisher, EmailPublisher, ResumeAnalysisPublisher, ResumeVectorPublisher, SearchPublisher,
                         VacancyVectorPublisher)

log = _log.getChild("producer.manage")


class ProducerManager:
    """`analysis_publisher` e `email_publisher` vão nos serviços de candidatura; `vacancy_vector_publisher` e
    `resume_vector_publisher` vão no `Indexing` (vagas e currículos salvos). `producer` serve de `publisher` do consumer
    (DLQ)."""

    def __init__(self, settings: Settings):
        self.topics = KafkaTopics.from_settings(settings)
        self.producer = KafkaProducer(settings)
        self.analysis_publisher = ResumeAnalysisPublisher(self.producer, self.topics)
        self.email_publisher = EmailPublisher(self.producer, self.topics)
        self.vacancy_vector_publisher = VacancyVectorPublisher(self.producer, self.topics)
        self.resume_vector_publisher = ResumeVectorPublisher(self.producer, self.topics)
        self.search_publisher = SearchPublisher(self.producer, self.topics)
        self.chat_publisher = ChatPublisher(self.producer, self.topics)
        self.chat_vector_publisher = ChatVectorPublisher(self.producer, self.topics)

    async def close(self) -> None:
        await self.producer.close()
