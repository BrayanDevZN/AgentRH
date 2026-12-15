"""Tarefas de fundo do consumer: reenfileirar candidaturas paradas e acertar o Qdrant com o banco."""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from logs import log as _log
from repository.database.models import ResumeStatus

log = _log.getChild("consumers.schedule")

PENDING_MIN_AGE = timedelta(minutes=3)
PENDING_COOLDOWN = timedelta(minutes=10)
SCHEDULE_SECONDS = 60
RECONCILE_ATTEMPTS = 5


def _utc(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


class PendingResumeRepublisher:
    """Rede de segurança do envio: as pending há mais de 3 min voltam para a fila, no máx. uma vez a cada 10 min."""

    def __init__(self, resume_aside, analysis_publisher):
        self.resumes, self.publisher = resume_aside, analysis_publisher
        self._last: dict[int, datetime] = {}

    async def republish_due(self) -> int:
        now = datetime.now(timezone.utc)
        pending = await self.resumes.find_all(ResumeStatus.PENDING, None)
        ids = {r.id for r in pending}
        for stale in [k for k in self._last if k not in ids]:
            del self._last[stale]  # esquece as que já saíram de pending
        count = 0
        for r in pending:
            if r.created_at is None or now - _utc(r.created_at) < PENDING_MIN_AGE:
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


async def reconcile(name: str, service) -> None:
    """Ao subir, acerta o Qdrant com o banco (`service.reconcile()`). Se o Qdrant ainda não estiver pronto, tenta de
    novo com espera crescente."""
    for attempt in range(1, RECONCILE_ATTEMPTS + 1):
        try:
            added, removed = await service.reconcile()
            if added or removed:
                log.info("Qdrant acertado (%s): %d indexado(s), %d removido(s)", name, added, removed)
            return
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            log.warning("Não foi possível acertar o Qdrant (%s, tentativa %d): %r", name, attempt, e)
            await asyncio.sleep(10 * attempt)
