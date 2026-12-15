"""Serviço consumer: lê as filas de análise e de e-mail, reenfileira candidaturas pending e confere os tópicos.

`python -m rhhub.consumer` (a API só publica nas filas; quem lê é este serviço).
"""

import asyncio
import logging
import os
import signal

from rhhub import container as container_mod
from rhhub.domain.models import EmailMessage
from rhhub.infra.config.settings import Settings
from rhhub.infra.messaging.kafka import (ANALYSIS_RETRIES, EMAIL_RETRIES, VECTOR_RETRIES, TopicConsumer,
                                         parse_analysis_message, parse_email_message,
                                         parse_resume_vector_message, parse_vector_message)

log = logging.getLogger("rhhub.consumer")


async def reconcile_vacancies(c) -> None:
    """Ao subir, acerta o Qdrant com o banco: indexa as vagas que faltam (as que já existiam, ou cujo aviso se perdeu)
    e tira as que não existem mais. Se o Qdrant ainda não estiver pronto, tenta de novo."""
    for attempt in range(1, 6):
        try:
            added, removed = await c.vector_service.reconcile()
            if added or removed:
                log.info("Qdrant acertado: %d vaga(s) indexada(s), %d removida(s)", added, removed)
            return
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            log.warning("Não foi possível acertar o Qdrant (tentativa %d): %r", attempt, e)
            await asyncio.sleep(10 * attempt)


async def reconcile_resumes(c) -> None:
    """Mesmo acerto para os currículos salvos (busca de candidatos)."""
    for attempt in range(1, 6):
        try:
            added, removed = await c.resume_index_service.reconcile()
            if added or removed:
                log.info("Qdrant acertado: %d currículo(s) indexado(s), %d removido(s)", added, removed)
            return
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            log.warning("Não foi possível acertar os currículos no Qdrant (tentativa %d): %r", attempt, e)
            await asyncio.sleep(10 * attempt)


async def main() -> None:
    settings = Settings.from_env()
    c = container_mod.build(settings)
    await c.start()
    kafka, topics = settings.kafka, c.topics

    async def on_analysis(payload: str) -> None:
        await c.analyze.execute(parse_analysis_message(payload))

    async def on_email(payload: str) -> None:
        message: EmailMessage = parse_email_message(payload)
        await c.deliver_email.execute(message)

    async def on_vector(payload: str) -> None:
        action, vacancy_id = parse_vector_message(payload)
        await c.vector_service.execute(action, vacancy_id)

    async def on_resume_vector(payload: str) -> None:
        action, saved_resume_id = parse_resume_vector_message(payload)
        await c.resume_index_service.execute(action, saved_resume_id)

    consumers = [
        TopicConsumer(kafka, topics.analysis, topics.analysis_group, ANALYSIS_RETRIES, on_analysis, c.dead_letters,
                      c.kafka, topics),
        TopicConsumer(kafka, topics.email, topics.email_group, EMAIL_RETRIES, on_email, c.dead_letters, c.kafka,
                      topics),
        TopicConsumer(kafka, topics.vector, topics.vector_group, VECTOR_RETRIES, on_vector, c.dead_letters, c.kafka,
                      topics),
    ]
    tasks = [asyncio.create_task(consumer.run()) for consumer in consumers]
    tasks += [asyncio.create_task(c.republisher.run()), asyncio.create_task(c.topic_ensurer.run()),
              asyncio.create_task(reconcile_vacancies(c)),
              asyncio.create_task(reconcile_resumes(c))]

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    log.info("Consumer no ar")
    await stop.wait()
    for consumer in consumers:
        consumer.stop()
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await c.close()


if __name__ == "__main__":
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logging.getLogger("aiokafka").setLevel(logging.WARNING)
    asyncio.run(main())
