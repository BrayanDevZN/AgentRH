"""Nomes dos tópicos, das filas de mensagens mortas (.DLT) e dos grupos de consumo."""

from __future__ import annotations

from config.settings import Kafka as KafkaSettings
from config.settings import Settings

DLT_SUFFIX = ".DLT"


class KafkaTopics:
    email_group = "rhhub-email"
    analysis_group = "rhhub-analysis"
    vector_group = "rhhub-vector"
    resume_vector_group = "rhhub-resume-vector"
    search_group = "rhhub-search"

    def __init__(self, email: str = "email.send", analysis: str = "resume.analysis", partitions: int = 3,
                 vector: str = "vacancy.vector", resume_vector: str = "resume.vector",
                 search: str = "search.save"):
        self.email, self.analysis, self.partitions, self.vector = email, analysis, partitions, vector
        self.resume_vector, self.search = resume_vector, search

    @staticmethod
    def from_settings(settings: KafkaSettings | Settings) -> "KafkaTopics":
        kafka = settings.kafka if isinstance(settings, Settings) else settings
        return KafkaTopics(kafka.email_topic, kafka.analysis_topic, kafka.partitions, kafka.vector_topic,
                           kafka.resume_vector_topic, kafka.search_topic)

    @staticmethod
    def dead_letter_of(topic: str) -> str:
        return topic + DLT_SUFFIX

    @property
    def main(self) -> list[str]:
        """Os tópicos de trabalho (sem as filas de mensagens mortas)."""
        return [self.email, self.analysis, self.vector, self.resume_vector, self.search]

    @property
    def all(self) -> list[str]:
        """Cada tópico de trabalho seguido do seu .DLT (com as mesmas partições: a mensagem morta vai para a mesma)."""
        return [name for topic in self.main for name in (topic, self.dead_letter_of(topic))]
