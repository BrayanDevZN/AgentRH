"""Produtor do Kafka: envia as mensagens que os consumers leem."""

from .kafka import KafkaProducer
from .manage import ProducerManager
from .publishers import EmailPublisher, ResumeAnalysisPublisher, ResumeVectorPublisher, SearchPublisher, VacancyVectorPublisher

__all__ = ["EmailPublisher", "KafkaProducer", "ProducerManager", "ResumeAnalysisPublisher", "ResumeVectorPublisher",
           "SearchPublisher", "VacancyVectorPublisher"]
