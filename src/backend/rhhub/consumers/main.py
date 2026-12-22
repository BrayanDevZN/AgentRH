"""Ponto de partida do consumer: `python -m consumers.main`.

Lê as filas (análise, e-mail, vagas, currículos e trocas do assistente no Qdrant, e a gravação das trocas), reenfileira candidaturas pending, confere os tópicos e
acerta o Qdrant com o banco. A API só publica nas filas; quem lê é este serviço.
"""

from __future__ import annotations

import asyncio
import signal

from app.container import Container
from config.settings import Settings
from logs import log as _log

from .manage import ConsumerManager
from .schedule import PendingResumeRepublisher, reconcile

log = _log.getChild("consumers.main")


async def run(settings: Settings | None = None) -> None:
    settings = settings or Settings.from_env()
    c = Container(settings)
    await c.start()
    manager = ConsumerManager(settings, c.analyze, c.deliver_email, c.vacancy_vector_service,
                              c.resume_indexing_service, c.save_search, c.save_chat, c.chat_vector_service,
                              c.aside.dead_letter_aside,
                              c.producer.producer)
    republisher = PendingResumeRepublisher(c.aside.resume_aside, c.producer.analysis_publisher)

    manager.start()
    tasks = [asyncio.create_task(republisher.run(), name="republisher"),
             asyncio.create_task(c.topic_ensurer.run(), name="topic-ensurer"),
             asyncio.create_task(reconcile("vagas", c.vacancy_vector_service), name="reconcile-vagas"),
             asyncio.create_task(reconcile("currículos", c.resume_indexing_service), name="reconcile-curriculos"),
             asyncio.create_task(reconcile("assistente", c.chat_vector_service), name="reconcile-assistente")]

    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(sig, stop.set)
    log.info("Consumer no ar")
    await stop.wait()

    log.info("Encerrando o consumer")
    await manager.stop()
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)
    await c.close()


if __name__ == "__main__":
    asyncio.run(run())
