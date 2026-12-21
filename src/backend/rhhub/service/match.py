"""O filtro da IA usado nos dois sentidos (vagas para o currículo e currículos para a vaga): cada par é julgado
sozinho, `match` ou `no_match`, em lotes de BATCH_SIZE tarefas ao mesmo tempo."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Literal

from pydantic import BaseModel, ValidationError

import exceptions as ex
from logs import log as _log

log = _log.getChild("service.match")

BATCH_SIZE = 2               # pares avaliados pela IA ao mesmo tempo
MAX_FORMAT_ATTEMPTS = 3
HEARTBEAT_SECONDS = 20.0     # repete o progresso enquanto espera: o proxy corta respostas paradas
CACHE_TTL = timedelta(seconds=60)


class MatchOutput(BaseModel):
    decision: Literal["match", "no_match"]


@dataclass(frozen=True)
class Progress:
    done: int
    total: int


@dataclass(frozen=True)
class Existing:
    """Já havia uma busca para esse currículo ou vaga: ela vai ser atualizada."""

    search_id: int


@dataclass(frozen=True)
class Evaluated:
    """Um lote pronto, na ordem de entrada."""

    approved: list
    failed: list[tuple[object, BaseException]]  # erro é diferente de recusa
    done: int
    total: int


def parse_match(raw: str | None) -> bool:
    """True se combina. Tolera maiúsculas, aspas, crase e ponto final; o resto é Unprocessable (as mensagens vão em
    inglês porque são devolvidas à IA)."""
    text = (raw or "").strip().strip("`\"'*.").strip().lower()
    try:
        return MatchOutput(decision=text).decision == "match"
    except ValidationError:
        raise ex.Unprocessable("the answer must be exactly one word: match or no_match") from None


async def ask_match(agent, user_input: str, prompts: Sequence[str], label: str) -> bool:
    """Pergunta à IA; resposta fora do formato é pedida de novo. Esgotadas as tentativas, levanta Unprocessable."""
    feedback, error = "", None
    for attempt in range(1, MAX_FORMAT_ATTEMPTS + 1):
        raw = await agent.respond(user_input + feedback, prompts=prompts)
        try:
            return parse_match(raw)
        except ex.Unprocessable as e:
            error = e
            log.warning("%s: resposta da IA fora do formato (tentativa %d de %d)", label, attempt,
                        MAX_FORMAT_ATTEMPTS)
            feedback = f"\n\nFORMAT_ERROR_IN_YOUR_PREVIOUS_ANSWER: {e.message}"
    raise error


async def evaluate_in_batches(items: list,
                              evaluate: Callable[[object], Awaitable[bool]]) -> AsyncIterator[Progress | Evaluated]:
    """Se quem consome parar no meio (a pessoa fechou a tela), as tarefas em andamento são canceladas."""
    total = len(items)
    for start in range(0, total, BATCH_SIZE):
        batch = items[start:start + BATCH_SIZE]
        tasks = [asyncio.create_task(evaluate(item)) for item in batch]
        try:
            pending = set(tasks)
            while pending:
                _, pending = await asyncio.wait(pending, timeout=HEARTBEAT_SECONDS)
                if pending:
                    yield Progress(start, total)
        finally:
            for task in tasks:
                task.cancel()  # não faz nada nas que já terminaram
        approved, failed = [], []
        for item, task in zip(batch, tasks):
            error = task.exception()
            if error is not None:
                failed.append((item, error))
            elif task.result():
                approved.append(item)
        yield Evaluated(approved, failed, start + len(batch), total)
