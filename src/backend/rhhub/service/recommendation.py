"""Recomendação de vagas: o candidato envia o currículo, o sistema lê o texto, gera os embeddings e devolve as vagas
mais parecidas. Opcionalmente já envia o currículo para todas elas."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

from rhhub.domain import exceptions as ex
from rhhub.domain.models import User, Vacancy
from rhhub.service.resume import MAX_BYTES

log = logging.getLogger(__name__)

RESULTS = 10          # vagas devolvidas
MIN_SCORE = 0.25      # similaridade mínima (cosseno, 0 a 1): abaixo disso a vaga não tem relação com o currículo
CANDIDATES = 40       # quantas vagas o vetor traz para o reranking ordenar
CHUNK_CHARS = 500     # o modelo lê pouco texto por vez: o currículo vai em trechos
MIN_CHUNK_CHARS = 40
MAX_CHUNKS = 8


def chunks(text: str) -> list[str]:
    """Divide o currículo em trechos de ~500 caracteres (no limite de palavra). Passando de 8, escolhe trechos
    espalhados pelo texto inteiro."""
    words = text.split()
    parts, current = [], []
    for word in words:
        current.append(word)
        if sum(len(w) + 1 for w in current) >= CHUNK_CHARS:
            parts.append(" ".join(current))
            current = []
    if current:
        parts.append(" ".join(current))
    parts = [p for p in parts if len(p) >= MIN_CHUNK_CHARS] or ([" ".join(words)] if words else [])
    if len(parts) > MAX_CHUNKS:
        step = (len(parts) - 1) / (MAX_CHUNKS - 1)
        parts = [parts[round(i * step)] for i in range(MAX_CHUNKS)]
    return parts


@dataclass(frozen=True)
class Recommendation:
    vacancy: Vacancy
    score: float
    status: str          # "open" | "sent" | "already" | "failed"
    error: str | None = None


class RecommendationService:
    def __init__(self, store, extractor, vacancies, resumes, resume_service, clock, saved=None):
        self.store, self.extractor, self.vacancies = store, extractor, vacancies
        self.resumes, self.resume_service, self.clock, self.saved = resumes, resume_service, clock, saved

    async def recommend(self, actor: User, file_name: str | None, content: bytes | None,
                        apply_all: bool = False, saved_resume_id: int | None = None) -> list[Recommendation]:
        """O currículo vem de um arquivo enviado ou de um currículo salvo do próprio candidato."""
        if saved_resume_id is not None and not content:
            found = await self.saved.find_by_id(saved_resume_id) if self.saved else None
            file = await self.saved.find_file(saved_resume_id) if found else None
            if found is None or file is None or found.user_id != actor.id:
                raise ex.NotFound("Currículo salvo não encontrado.")
            file_name, content = file.file_name, file.content
        if not content:
            raise ex.Invalid("Envie o currículo.")
        if len(content) > MAX_BYTES:
            raise ex.Invalid("O currículo pode ter no máximo 5 MB.")
        type_ = self.extractor.detect(content)
        if type_ is None:
            raise ex.Invalid("O currículo precisa ser PDF ou DOCX.")
        text = self.extractor.extract(content, type_)
        if not text.strip():
            raise ex.Unprocessable("Não encontrei texto nesse currículo. Se for um PDF escaneado, envie outro.")

        # Busca com folga: as encerradas saem depois e ainda sobram vagas para devolver.
        hits = await self.store.query_many(chunks(text), limit=RESULTS * 2, min_score=MIN_SCORE,
                                           candidates=CANDIDATES)
        by_id = {v.id: v for v in await self.vacancies.find_all()}
        applied = {r.vacancy_id for r in await self.resumes.find_by_user_id(actor.id)}
        now = self.clock()
        found = [(by_id[h["vacancy_id"]], h["score"]) for h in hits
                 if h["vacancy_id"] in by_id and not by_id[h["vacancy_id"]].is_expired(now)]
        # O reranking escolhe quais vagas entram; a lista sai da mais para a menos parecida (a nota mostrada)
        found = sorted(found, key=lambda item: item[1], reverse=True)[:RESULTS]

        result = []
        for vacancy, score in found:
            if vacancy.id in applied:
                result.append(Recommendation(vacancy, score, "already"))
            elif not apply_all:
                result.append(Recommendation(vacancy, score, "open"))
            else:
                result.append(await self._apply(actor, vacancy, score, file_name, content))
        return result

    async def _apply(self, actor: User, vacancy: Vacancy, score: float, file_name, content: bytes) -> Recommendation:
        try:
            await self.resume_service.submit(actor, vacancy.id, file_name, content)
            return Recommendation(vacancy, score, "sent")
        except ex.Conflict:
            return Recommendation(vacancy, score, "already")
        except ex.DomainException as e:
            return Recommendation(vacancy, score, "failed", e.message)
        except Exception as e:  # noqa: BLE001
            log.warning("Candidatura automática à vaga %s falhou: %r", vacancy.id, e)
            return Recommendation(vacancy, score, "failed", "Não foi possível enviar agora.")
