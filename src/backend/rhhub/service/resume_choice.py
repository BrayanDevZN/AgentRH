"""Quando a mesma pessoa aparece na busca com mais de um currículo, escolhe o melhor deles para a vaga.

    1. o reranking dá uma nota (bruta, pode ser negativa) a cada currículo contra a vaga;
    2. só negativas: desloca todas (a ordem e as distâncias não mudam); mistura: os negativos saem;
    3. sai quem estiver mais longe do melhor que a distância média, desde que a diferença passe de FLOOR;
    4. depois de 2 e de 3, se sobrou um só, é ele; se sobrou mais de um, um agente de IA escolhe.
"""

from __future__ import annotations

import re

import exceptions as ex
from logs import log as _log

log = _log.getChild("service.resume_choice")

FLOOR = 1.0  # diferença menor que isso (em pontos da nota bruta) é empate: ninguém sai por ela
MAX_FORMAT_ATTEMPTS = 3
PROMPTS = ("resume_choice",)


def narrow(scores: list[float]) -> list[int]:
    """Os índices que continuam, na ordem original. Nunca devolve vazio."""
    values = list(scores)
    keep = list(range(len(values)))
    if all(v < 0 for v in values):
        low = min(values)
        values = [v - low for v in values]  # a regra abaixo só usa diferenças: deslocar não muda o resultado
    elif any(v < 0 for v in values):
        keep = [i for i in keep if values[i] >= 0]
        if len(keep) == 1:
            return keep
    best = max(values[i] for i in keep)
    limit = best - sum(best - values[i] for i in keep) / len(keep)
    return [i for i in keep if values[i] >= limit or best - values[i] < FLOOR]


class ResumeChooser:
    def __init__(self, reranker, agent):
        self.reranker, self.agent = reranker, agent

    async def choose(self, job: str, options: list[tuple[int, str]], considerations: str | None = None) -> int:
        """`options`: (id do currículo, texto). Devolve o id do escolhido."""
        keep = list(range(len(options)))
        if self.reranker is not None:
            scores = await self.reranker.score([(job, text) for _, text in options])
            keep = narrow(scores)
            log.info("Currículos %s: notas %s, ficaram %s", [i for i, _ in options],
                     [round(s, 2) for s in scores], [options[i][0] for i in keep])
            if len(keep) == 1:
                return options[keep[0]][0]
        return await self._ask(job, [options[i] for i in keep], considerations)

    async def _ask(self, job: str, options: list[tuple[int, str]], considerations: str | None) -> int:
        ids = {i for i, _ in options}
        preferences = "" if considerations is None else f"RECRUITER_PREFERENCES:\n{considerations}\n\n"
        base = f"JOB_DESCRIPTION:\n{job}\n\n{preferences}" + "\n\n".join(f"RESUME_{i}:\n{text}" for i, text in options)
        feedback, error = "", None
        for attempt in range(1, MAX_FORMAT_ATTEMPTS + 1):
            raw = await self.agent.respond(base + feedback, prompts=PROMPTS)
            found = re.fullmatch(r"(?:resume_)?(\d+)", (raw or "").strip().strip("`\"'*.").strip().lower())
            if found and int(found[1]) in ids:
                log.info("O agente escolheu o currículo %s entre %s", found[1], sorted(ids))
                return int(found[1])
            error = ex.Unprocessable(f"the answer must be exactly one of these ids: {sorted(ids)}")
            log.warning("Escolha do currículo fora do formato (tentativa %d de %d)", attempt, MAX_FORMAT_ATTEMPTS)
            feedback = f"\n\nFORMAT_ERROR_IN_YOUR_PREVIOUS_ANSWER: {error.message}"
        raise error
