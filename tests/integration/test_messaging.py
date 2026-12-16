"""Consumo com retry e DLQ, reenfileiramento de pending e (se houver um broker) Kafka de verdade."""

import os
import uuid
from datetime import timedelta

import pytest

import exceptions as ex
from config.settings import Kafka, Settings
from consumers import consumer as consumer_module
from consumers.messages import parse_email
from consumers.schedule import PendingResumeRepublisher
from producer import EmailPublisher, KafkaProducer, ResumeAnalysisPublisher, VacancyVectorPublisher
from repository.database.models import ResumeStatus
from repository.database.types import utcnow
from tests.integration.test_database import application, db, make_user, make_vacancy  # noqa: F401
from tests.support import RecordingPublisher
from topics import KafkaTopics, TopicEnsurer
from utils.sender import EmailMessage

class FakeBus:
    """Faz o papel do KafkaPublisher na hora de mandar para o .DLT."""

    def __init__(self):
        self.sent = []

    async def send(self, topic, key, payload, partition=None):
        self.sent.append((topic, key, payload, partition))


class Dlq:
    def __init__(self, fail_times=0):
        self.saved, self.fail_times = [], fail_times

    async def find_by_origin(self, topic, partition, offset):
        return next((d for d in self.saved
                     if (d.topic, d.kafka_partition, d.kafka_offset) == (topic, partition, offset)), None)

    async def save(self, d):
        if self.fail_times:
            self.fail_times -= 1
            raise RuntimeError("banco fora")
        d.id = len(self.saved) + 1
        self.saved.append(d)
        return d


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    async def instant(_):
        return None

    monkeypatch.setattr(consumer_module.asyncio, "sleep", instant)


def consumer(handler, retries=3, dlq=None, bus=None):
    topics = KafkaTopics()
    return consumer_module.TopicConsumer(Settings(kafka=Kafka(retry_interval=2)), topics.analysis,
                                         topics.analysis_group, retries, handler, dlq or Dlq(), bus or FakeBus(),
                                         topics)


async def test_sucesso_roda_uma_vez():
    calls = []

    async def handler(payload):
        calls.append(payload)

    dlq = Dlq()
    await consumer(handler, dlq=dlq).process('{"resumeId": 1}', "1", 0, 5)
    assert calls == ['{"resumeId": 1}'] and dlq.saved == []


async def test_repete_e_se_recupera():
    calls = []

    async def handler(payload):
        calls.append(1)
        if len(calls) < 3:
            raise RuntimeError("IA fora do ar")

    dlq = Dlq()
    await consumer(handler, dlq=dlq).process("{}", "1", 0, 5)
    assert len(calls) == 3 and dlq.saved == []


async def test_esgotadas_as_tentativas_vai_para_a_dlq_e_para_o_dlt():
    calls, dlq, bus = [], Dlq(), FakeBus()

    async def handler(payload):
        calls.append(1)
        raise ex.Unprocessable("fora do formato")

    await consumer(handler, retries=3, dlq=dlq, bus=bus).process('{"resumeId": 9}', "9", 2, 77)
    assert len(calls) == 4  # a primeira mais três repetições
    saved = dlq.saved[0]
    assert (saved.topic, saved.message_key, saved.kafka_partition, saved.kafka_offset, saved.attempts) == ("resume.analysis", "9", 2, 77, 4)
    assert bus.sent == [("resume.analysis.DLT", "9", '{"resumeId": 9}', 2)]  # mesma partição


@pytest.mark.parametrize("error", [ValueError("json ruim"), TypeError("x"), ex.Invalid("e-mail inválido")])
async def test_o_que_nao_adianta_repetir_vai_direto_para_a_dlq(error):
    calls, dlq = [], Dlq()

    async def handler(payload):
        calls.append(1)
        raise error

    await consumer(handler, dlq=dlq).process("x", None, 0, 1)
    assert len(calls) == 1 and dlq.saved[0].attempts == 1


async def test_falha_ao_gravar_na_dlq_repete_ate_conseguir():
    dlq, bus = Dlq(fail_times=2), FakeBus()

    async def handler(payload):
        raise ValueError("x")

    await consumer(handler, dlq=dlq, bus=bus).process("x", "1", 0, 1)
    assert len(dlq.saved) == 1 and len(bus.sent) == 1  # o job nunca se perde


async def test_reenfileira_so_pending_antigas_e_respeita_o_intervalo(db):  # noqa: F811
    u, v = await make_user(db), await make_vacancy(db)
    resumes = db.operations.resume_operations
    ago = utcnow() - timedelta(minutes=10)
    old = await resumes.create(application(u.id, v.id, created_at=ago))
    u2 = await make_user(db, "b@gmail.com", "11111111111")
    await resumes.create(application(u2.id, v.id))
    u3 = await make_user(db, "c@gmail.com", "22222222222")
    await resumes.create(application(u3.id, v.id, status=ResumeStatus.APROVED, created_at=ago))
    pub = RecordingPublisher()
    republisher = PendingResumeRepublisher(resumes, pub)
    assert await republisher.republish_due() == 1 and pub.sent == [(old.id,)]
    assert await republisher.republish_due() == 0  # ainda no intervalo de 10 minutos
    pub.fail = True
    republisher._last.clear()
    assert await republisher.republish_due() == 0  # falha não derruba a rodada


async def test_publicadores_montam_as_mensagens():
    bus, topics = FakeBus(), KafkaTopics()
    await ResumeAnalysisPublisher(bus, topics).publish(42)
    await EmailPublisher(bus, topics).publish(42, EmailMessage.html("a@gmail.com", "Assunto", "<html/>"))
    await VacancyVectorPublisher(bus, topics).publish("upsert", 3)
    assert bus.sent[0][:3] == ("resume.analysis", "42", '{"resumeId": 42}')
    assert bus.sent[1][0] == "email.send" and bus.sent[1][1] == "42"
    assert parse_email(bus.sent[1][2]).subject == "Assunto"
    assert bus.sent[2][:3] == ("vacancy.vector", "3", '{"action": "upsert", "vacancyId": 3}')
    with pytest.raises(ex.Invalid):
        await VacancyVectorPublisher(bus, topics).publish("outra", 3)


@pytest.mark.skipif(not os.environ.get("KAFKA_TEST_URL"), reason="defina KAFKA_TEST_URL para testar com um broker")
async def test_kafka_de_verdade_publica_consome_e_manda_para_a_dlq():
    import asyncio

    suffix = uuid.uuid4().hex[:6]
    topics = KafkaTopics(f"email.{suffix}", f"analysis.{suffix}", 3, f"vector.{suffix}", f"resume-vector.{suffix}")
    settings = Settings(kafka=Kafka(url=os.environ["KAFKA_TEST_URL"], api_key=os.environ.get("KAFKA_TEST_KEY", ""),
                                    retry_interval=0.1))
    await TopicEnsurer(settings, topics).ensure()
    bus, dlq, done = KafkaProducer(settings), Dlq(), asyncio.Event()

    async def handler(payload):
        if '"boom"' in payload:
            raise RuntimeError("boom")
        done.set()

    c = consumer_module.TopicConsumer(settings, topics.analysis, f"g-{suffix}", 1, handler, dlq, bus, topics)
    task = asyncio.create_task(c.run())
    try:
        await ResumeAnalysisPublisher(bus, topics).publish(7)
        await asyncio.wait_for(done.wait(), 30)
        await bus.send(topics.analysis, "8", '{"boom": 1}')
        for _ in range(300):
            if dlq.saved:
                break
            await asyncio.sleep(0.1)
        assert dlq.saved and dlq.saved[0].message_key == "8"
    finally:
        c.stop()
        task.cancel()
        await bus.close()
