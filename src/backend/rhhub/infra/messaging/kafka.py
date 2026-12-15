"""Kafka: conexão, tópicos, publicação, consumo com retry e DLQ, reenfileiramento e conferência dos tópicos.

- KAFKA_URL vazia ou none: Kafka local (localhost:9092). KAFKA_API_KEY preenchida: SASL_PLAINTEXT/PLAIN.
- Três tópicos (resume.analysis, email.send e vacancy.vector), cada um com 3 partições, mais os .DLT (também 3: a mensagem morta vai
  para a mesma partição).
- Falhou: novas tentativas com espera crescente (2 s, 4 s, 8 s) e, no fim, tabela dead_letters + .DLT. Mensagem
  malformada ou e-mail inválido não adianta repetir: vai direto para a DLQ (1 tentativa).
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import re
from datetime import timedelta
from typing import Awaitable, Callable

from rhhub.domain import exceptions as ex
from rhhub.domain.models import DeadLetter, EmailMessage, ResumeStatus, utcnow
from rhhub.infra.config.settings import Kafka as KafkaSettings

log = logging.getLogger(__name__)

DLT_SUFFIX = ".DLT"
DEFAULT_PORT = 9092
LOCAL = f"localhost:{DEFAULT_PORT}"
SAFE = re.compile(r"^[A-Za-z0-9_-]+$")

ANALYSIS_RETRIES = 3
EMAIL_RETRIES = 2
VECTOR_RETRIES = 3
VECTOR_ACTIONS = ("upsert", "delete")
PRODUCER_REQUEST_TIMEOUT_MS = 8_000
START_TIMEOUT = 5.0
SEND_TIMEOUT = 12.0

PENDING_MIN_AGE = timedelta(minutes=3)
PENDING_COOLDOWN = timedelta(minutes=10)
SCHEDULE_SECONDS = 60


def parse_bootstrap(raw: str | None) -> str:
    """Aceita host, host:porta, kafka://host:porta, PLAINTEXT://host:porta e lista separada por vírgula."""
    if raw is None or raw.strip() == "" or raw.strip().lower() in ("none", "null"):
        return LOCAL
    servers = []
    for part in raw.split(","):
        address = re.sub(r"/+$", "", re.sub(r"^[A-Za-z_+]+://", "", part.strip()))
        if not address:
            continue
        host, _, port_text = address.rpartition(":") if ":" in address else (address, "", "")
        port = DEFAULT_PORT
        if port_text:
            try:
                port = int(port_text)
            except ValueError:
                raise ValueError(f"KAFKA_URL com porta inválida: {part.strip()}") from None
        if not host.strip() or not 1 <= port <= 65535:
            raise ValueError(f"KAFKA_URL inválida: {part.strip()}")
        servers.append(f"{host}:{port}")
    if not servers:
        raise ValueError(f"KAFKA_URL inválida: {raw}")
    return ",".join(servers)


def connection_kwargs(kafka: KafkaSettings) -> dict:
    """Propriedades de conexão comuns a admin, produtor e consumidor."""
    kwargs: dict = {"bootstrap_servers": parse_bootstrap(kafka.url)}
    if kafka.has_api_key:
        user = kafka.api_user.strip() or "rhhub"
        key = kafka.api_key.strip()
        if not SAFE.match(user) or not SAFE.match(key):
            raise ValueError("KAFKA_API_USER e KAFKA_API_KEY só podem ter letras, números, '_' e '-'")
        kwargs.update(security_protocol="SASL_PLAINTEXT", sasl_mechanism="PLAIN", sasl_plain_username=user,
                      sasl_plain_password=key)
    return kwargs


class KafkaTopics:
    def __init__(self, email: str = "email.send", analysis: str = "resume.analysis", partitions: int = 3,
                 vector: str = "vacancy.vector", resume_vector: str = "resume.vector"):
        self.email, self.analysis, self.partitions, self.vector = email, analysis, partitions, vector
        self.resume_vector = resume_vector

    email_group = "rhhub-email"
    analysis_group = "rhhub-analysis"
    vector_group = "rhhub-vector"
    resume_vector_group = "rhhub-resume-vector"

    @staticmethod
    def dead_letter_of(topic: str) -> str:
        return topic + DLT_SUFFIX

    @property
    def all(self) -> list[str]:
        return [self.email, self.dead_letter_of(self.email), self.analysis, self.dead_letter_of(self.analysis),
                self.vector, self.dead_letter_of(self.vector), self.resume_vector,
                self.dead_letter_of(self.resume_vector)]


class KafkaPublisher:
    """Publica e só termina quando o broker confirma (acks=all). O produtor sobe sob demanda, na primeira mensagem."""

    def __init__(self, kafka: KafkaSettings):
        self.kafka = kafka
        self._producer = None
        self._lock = asyncio.Lock()

    async def _get(self):
        async with self._lock:
            if self._producer is None:
                from aiokafka import AIOKafkaProducer

                producer = AIOKafkaProducer(
                    acks="all", enable_idempotence=True, request_timeout_ms=PRODUCER_REQUEST_TIMEOUT_MS,
                    connections_max_idle_ms=30_000, **connection_kwargs(self.kafka))
                await asyncio.wait_for(producer.start(), START_TIMEOUT)
                self._producer = producer
            return self._producer

    async def send(self, topic: str, key: str | None, payload: str, partition: int | None = None) -> None:
        try:
            producer = await self._get()
            await asyncio.wait_for(
                await producer.send(topic, value=payload.encode(), key=key.encode() if key else None,
                                    partition=partition), SEND_TIMEOUT)
        except Exception:
            await self.close()  # a próxima mensagem abre uma conexão nova
            raise

    async def close(self) -> None:
        producer, self._producer = self._producer, None
        if producer is not None:
            try:
                await asyncio.wait_for(producer.stop(), 5)
            except Exception:  # noqa: BLE001
                pass


class ResumeAnalysisPublisher:
    def __init__(self, kafka: KafkaPublisher, topics: KafkaTopics):
        self.kafka, self.topics = kafka, topics

    async def publish(self, resume_id: int) -> None:
        await self.kafka.send(self.topics.analysis, str(resume_id), json.dumps({"resumeId": resume_id}))


class EmailPublisher:
    def __init__(self, kafka: KafkaPublisher, topics: KafkaTopics):
        self.kafka, self.topics = kafka, topics

    async def publish(self, resume_id: int | None, message: EmailMessage) -> None:
        payload = {"resumeId": resume_id, "to": message.to, "subject": message.subject, "content": message.content,
                   "type": message.type}
        if message.image:
            payload["image"] = base64.b64encode(message.image).decode("ascii")
            payload["imageType"] = message.image_type
        await self.kafka.send(self.topics.email, None if resume_id is None else str(resume_id), json.dumps(payload))


class VacancyVectorPublisher:
    """Pede para o consumer criar/atualizar (`upsert`) ou apagar (`delete`) a vaga no Qdrant. A chave é o id da vaga:
    os eventos da mesma vaga ficam na mesma partição, em ordem."""

    def __init__(self, kafka: KafkaPublisher, topics: KafkaTopics):
        self.kafka, self.topics = kafka, topics

    async def publish(self, action: str, vacancy_id: int) -> None:
        if action not in VECTOR_ACTIONS:
            raise ValueError(f"Ação inválida: {action}")
        await self.kafka.send(self.topics.vector, str(vacancy_id),
                              json.dumps({"action": action, "vacancyId": vacancy_id}))


class ResumeVectorPublisher:
    """Pede para o consumer indexar (`upsert`) ou apagar (`delete`) um currículo salvo no Qdrant. A chave é o id do
    currículo: os eventos do mesmo currículo ficam na mesma partição, em ordem."""

    def __init__(self, kafka: KafkaPublisher, topics: KafkaTopics):
        self.kafka, self.topics = kafka, topics

    async def publish(self, action: str, saved_resume_id: int) -> None:
        if action not in VECTOR_ACTIONS:
            raise ValueError(f"Ação inválida: {action}")
        await self.kafka.send(self.topics.resume_vector, str(saved_resume_id),
                              json.dumps({"action": action, "savedResumeId": saved_resume_id}))


def parse_resume_vector_message(payload: str) -> tuple[str, int]:
    data = json.loads(payload)
    if not isinstance(data, dict) or data.get("action") not in VECTOR_ACTIONS or data.get("savedResumeId") is None:
        raise ValueError("Mensagem de currículo inválida")
    return data["action"], int(data["savedResumeId"])


def parse_vector_message(payload: str) -> tuple[str, int]:
    data = json.loads(payload)
    if not isinstance(data, dict) or data.get("action") not in VECTOR_ACTIONS or data.get("vacancyId") is None:
        raise ValueError("Mensagem de vaga inválida")
    return data["action"], int(data["vacancyId"])


def parse_analysis_message(payload: str) -> int:
    data = json.loads(payload)
    resume_id = data.get("resumeId") if isinstance(data, dict) else None
    if resume_id is None:
        raise ValueError("Mensagem de análise sem resumeId")
    return int(resume_id)


def parse_email_message(payload: str) -> EmailMessage:
    data = json.loads(payload)
    if not isinstance(data, dict):
        raise ValueError("Mensagem de e-mail inválida")
    image = base64.b64decode(data["image"]) if data.get("image") else None
    return EmailMessage(data.get("to"), data.get("subject"), data.get("content"), data.get("type") or "html",
                        image, data.get("imageType") if image else None)


def _not_retryable(error: BaseException) -> bool:
    return isinstance(error, (ValueError, TypeError, ex.Invalid))  # JSONDecodeError é ValueError


class TopicConsumer:
    """Lê um tópico (todas as partições, cada uma em ordem) e entrega cada mensagem ao handler."""

    def __init__(self, kafka: KafkaSettings, topic: str, group: str, retries: int,
                 handler: Callable[[str], Awaitable[None]], dead_letters, publisher: KafkaPublisher,
                 topics: KafkaTopics):
        self.kafka, self.topic, self.group, self.retries = kafka, topic, group, retries
        self.handler, self.dead_letters, self.publisher, self.topics = handler, dead_letters, publisher, topics
        self._stop = asyncio.Event()

    def stop(self) -> None:
        self._stop.set()

    async def run(self) -> None:
        from aiokafka import AIOKafkaConsumer

        while not self._stop.is_set():
            consumer = AIOKafkaConsumer(
                self.topic, group_id=self.group, enable_auto_commit=False, auto_offset_reset="earliest",
                max_poll_interval_ms=600_000, **connection_kwargs(self.kafka))
            try:
                await consumer.start()
                log.info("Consumer %s lendo %s", self.group, self.topic)
                while not self._stop.is_set():
                    batches = await consumer.getmany(timeout_ms=1000, max_records=50)
                    if batches:
                        await asyncio.gather(*(self._partition(consumer, tp, msgs) for tp, msgs in batches.items()))
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001 - broker fora do ar, rebalance...
                log.warning("Consumer %s: %r. Tentando de novo em 5 s", self.group, e)
                await asyncio.sleep(5)
            finally:
                try:
                    await asyncio.wait_for(consumer.stop(), 5)
                except Exception:  # noqa: BLE001
                    pass

    async def _partition(self, consumer, tp, messages) -> None:
        from aiokafka.structs import TopicPartition

        for message in messages:
            await self.process(message.value.decode() if message.value else "", message.key.decode()
                               if message.key else None, message.partition, message.offset)
            await consumer.commit({TopicPartition(tp.topic, tp.partition): message.offset + 1})

    async def process(self, payload: str, key: str | None, partition: int | None, offset: int | None) -> None:
        """Roda o handler com as repetições; esgotadas, manda para a DLQ. Só volta quando a mensagem foi tratada."""
        attempt = 0
        while True:
            try:
                await self.handler(payload)
                return
            except asyncio.CancelledError:
                raise
            except Exception as error:  # noqa: BLE001
                attempt += 1
                if _not_retryable(error) or attempt > self.retries:
                    await self._recover(payload, key, partition, offset, error, 1 if _not_retryable(error)
                                        else self.retries + 1)
                    return
                wait = self.kafka.retry_interval * (2 ** (attempt - 1))
                log.warning("%s[%s@%s] falhou (tentativa %d): %r. Repetindo em %.0fs", self.topic, partition, offset,
                            attempt, error, wait)
                await asyncio.sleep(wait)

    async def _recover(self, payload, key, partition, offset, error, attempts) -> None:
        """Grava na tabela dead_letters e publica no .DLT. Se falhar, repete até conseguir: o job nunca se perde."""
        failure = DeadLetter.failed(self.topic, key, partition, offset, payload, error, attempts)
        while True:
            try:
                saved = await self.dead_letters.save(failure)
                await self.publisher.send(self.topics.dead_letter_of(self.topic), key, payload, partition)
                log.error("Job %s[%s@%s] foi para a DLQ (id %s): %r", self.topic, partition, offset, saved.id, error)
                return
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                log.error("Não foi possível mandar %s[%s@%s] para a DLQ: %r. Tentando de novo", self.topic,
                          partition, offset, e)
                await asyncio.sleep(5)


class PendingResumeRepublisher:
    """Rede de segurança do envio: as pending há mais de 3 min voltam para a fila, no máx. uma vez a cada 10 min."""

    def __init__(self, resumes, publisher: ResumeAnalysisPublisher):
        self.resumes, self.publisher = resumes, publisher
        self._last: dict[int, object] = {}

    async def republish_due(self) -> int:
        now = utcnow()
        pending = await self.resumes.find_all(ResumeStatus.PENDING, None)
        ids = {r.id for r in pending}
        for stale in [k for k in self._last if k not in ids]:
            del self._last[stale]  # esquece as que já saíram de pending
        count = 0
        for r in pending:
            if r.created_at is None or now - r.created_at < PENDING_MIN_AGE:
                continue
            last = self._last.get(r.id)
            if last is not None and now - last < PENDING_COOLDOWN:
                continue
            self._last[r.id] = now
            try:
                await self.publisher.publish(r.id)
                count += 1
            except Exception as e:  # noqa: BLE001
                log.warning("Candidatura %s: reenfileirar falhou: %r", r.id, e)
        return count

    async def run(self) -> None:
        await asyncio.sleep(SCHEDULE_SECONDS)
        while True:
            try:
                count = await self.republish_due()
                if count:
                    log.info("%d candidatura(s) pending reenfileirada(s) para análise", count)
            except Exception as e:  # noqa: BLE001
                log.warning("Falha ao reenfileirar candidaturas pending: %r", e)
            await asyncio.sleep(SCHEDULE_SECONDS)


class TopicEnsurer:
    """Cria os tópicos que faltarem (o broker roda com criação automática desligada). Idempotente."""

    def __init__(self, kafka: KafkaSettings, topics: KafkaTopics):
        self.kafka, self.topics = kafka, topics

    async def ensure(self) -> None:
        from aiokafka.admin import AIOKafkaAdminClient, NewTopic
        from aiokafka.errors import TopicAlreadyExistsError

        admin = AIOKafkaAdminClient(request_timeout_ms=8_000, **connection_kwargs(self.kafka))
        try:
            await asyncio.wait_for(admin.start(), 8)
            existing = set(await asyncio.wait_for(admin.list_topics(), 8))
            missing = [NewTopic(name, self.topics.partitions, 1) for name in self.topics.all if name not in existing]
            if missing:
                try:
                    await asyncio.wait_for(admin.create_topics(missing), 8)
                    log.info("Tópicos criados: %s", [t.name for t in missing])
                except TopicAlreadyExistsError:
                    pass
        finally:
            try:
                await asyncio.wait_for(admin.close(), 5)
            except Exception:  # noqa: BLE001
                pass

    async def run(self) -> None:
        while True:
            try:
                await self.ensure()
            except Exception as e:  # noqa: BLE001
                log.warning("Não foi possível conferir os tópicos do Kafka: %r", e)
            await asyncio.sleep(SCHEDULE_SECONDS)
