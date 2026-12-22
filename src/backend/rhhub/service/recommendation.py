"""Recomendação de vagas: o candidato escolhe um currículo salvo, o sistema busca as vagas mais parecidas (vetor +
reranking) e a IA confere, uma a uma, se o currículo serve para cada vaga. As aprovadas saem em lotes, à medida que
ficam prontas. Opcionalmente já envia o currículo para elas.

A lista de aprovadas fica 60 s no cache, e só é gravada quando a busca termina inteira e sem erro."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator
from dataclasses import dataclass

import exceptions as ex
from logs import log as _log
from repository.database.models import ExecutionType, SearchType, User, Vacancy

from utils.locations import state as locations_state

from .analyze import MAX_RESUME_CHARS
from .execution import RESUME
from . import rules
from .match import CACHE_TTL, Evaluated, Existing, Progress, ask_match, evaluate_in_batches

log = _log.getChild("service.recommendation")

RESULTS = 20          # vagas que passam para o filtro da IA
MIN_SCORE = 0.25      # similaridade mínima (cosseno, 0 a 1): abaixo disso a vaga não tem relação com o currículo
CANDIDATES = 40       # quantas vagas o vetor traz para o reranking ordenar
CHUNK_CHARS = 500     # o modelo lê pouco texto por vez: o currículo vai em trechos
MIN_CHUNK_CHARS = 40
MAX_CHUNKS = 8
PROMPTS = ("vacancy_match",)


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


@dataclass(frozen=True)
class Search:
    """O que a busca já resolveu antes de começar a responder."""

    saved_resume_id: int
    candidates: list[tuple[Vacancy, float]]  # na ordem do reranking; vindo do cache, já são as aprovadas
    resume_text: str = ""
    cached: bool = False
    existing_id: int | None = None  # busca já salva para esse currículo
    filters: dict | None = None  # nicho, modelo de trabalho e local usados na busca
    preferences: str | None = None  # o que a pessoa prefere: a IA considera ao avaliar cada vaga


@dataclass(frozen=True)
class Batch:
    items: list[Recommendation]
    done: int
    total: int


@dataclass(frozen=True)
class Finished:
    sent: int
    failed: int
    unevaluated: int  # vagas que a IA não conseguiu avaliar (erro, não recusa)
    cached: bool


async def clean_filters(cities, niche: str | None, work_model: str | None, state: str | None, city: str | None,
                        neighborhood: str | None = None, street: str | None = None,
                        zip_code: str | None = None) -> dict | None:
    """Filtros opcionais da busca (nicho, modelo, estado, cidade, bairro, rua e CEP). A cidade é conferida no IBGE (e vira o nome oficial, que é o que o Qdrant guarda);
    só o estado também vale. Tudo vazio: sem filtro."""
    model = rules.work_model(work_model)
    found = {"niche": rules.vacancy_niche(niche), "work_model": model.value if model else None,
             "neighborhood": rules.address_part(neighborhood, "O bairro", 120),
             "street": rules.address_part(street, "A rua", 160), "zip_code": rules.zip_code(zip_code)}
    if city and city.strip():
        place = await cities.validate(f"{city}, {state}" if state and state.strip() else city)
        found["state"], found["city"] = place.state, place.name
    elif state and state.strip():
        found["state"] = locations_state(state)
    found = {k: v for k, v in found.items() if v}
    return found or None


def cache_key(user_id: int, saved_resume_id: int, filters: dict | None = None,
              preferences: str | None = None) -> str:
    """Com filtros ou preferências o resultado é outro: cada combinação tem a sua chave."""
    key = f"match:{user_id}:{saved_resume_id}"
    if not filters and not preferences:
        return key
    raw = json.dumps({"filters": filters, "preferences": preferences}, sort_keys=True)
    return f"{key}:{hashlib.sha1(raw.encode()).hexdigest()[:12]}"


def match_input(resume_text: str, vacancy: Vacancy, preferences: str | None = None) -> str:
    """O currículo vem primeiro: é igual em todas as chamadas, e o servidor do modelo pode reaproveitar o começo. As
    preferências de quem busca (se houver) vão no fim."""
    job = f"JOB_DESCRIPTION:\nTitle: {vacancy.name}\n{vacancy.description}"
    if vacancy.requirements is not None:
        job += f"\n\nREQUIREMENTS:\n{vacancy.requirements}"
    if vacancy.responsibilities is not None:
        job += f"\n\nRESPONSIBILITIES:\n{vacancy.responsibilities}"
    text = f"CANDIDATE_RESUME:\n{resume_text}\n\n{job}"
    if preferences:
        text += f"\n\nCANDIDATE_PREFERENCES:\n{preferences}"
    return text


class RecommendationService:
    def __init__(self, vacancy_vector_store, extractor, vacancy_aside, resume_aside, resume_service, clock,
                 saved_resume_aside, agent, cache, history, guard):
        self.store, self.extractor, self.vacancies = vacancy_vector_store, extractor, vacancy_aside
        self.resumes, self.resume_service, self.clock = resume_aside, resume_service, clock
        self.saved, self.agent, self.cache = saved_resume_aside, agent, cache
        self.history, self.guard = history, guard

    async def prepare(self, actor: User, saved_resume_id: int | None, refresh: bool = False,
                      filters: dict | None = None, preferences: str | None = None) -> Search:
        """Tudo o que pode falhar com um status HTTP, antes de o stream começar: confere o dono do currículo, olha o
        cache e, sem ele, lê o arquivo e faz a busca por similaridade com reranking."""
        if saved_resume_id is None:
            raise ex.Invalid("Escolha um currículo salvo.")
        found = await self.saved.find_by_id(saved_resume_id)
        if found is None or found.user_id != actor.id:
            raise ex.NotFound("Currículo salvo não encontrado.")

        existing = await self.history.find(actor.id, SearchType.VACANCY, saved_resume_id)
        existing_id = existing.id if existing else None
        cached = None if refresh else await self.cache.cache_list_get(cache_key(actor.id, saved_resume_id, filters, preferences))
        if cached is not None:
            log.info("Recomendação para %s: %d vaga(s) do cache", actor.email, len(cached))
            return Search(saved_resume_id, await self._from_cache(cached), cached=True, existing_id=existing_id,
                          filters=filters, preferences=preferences)

        text = await self._read(saved_resume_id)
        # Busca com folga: as encerradas saem depois e ainda sobram vagas para o filtro.
        hits = await self.store.query_many(chunks(text), limit=RESULTS * 2, min_score=MIN_SCORE,
                                           candidates=CANDIDATES, filters=filters)
        by_id = {v.id: v for v in await self.vacancies.find_all()}
        now = self.clock()
        candidates = [(by_id[h["vacancy_id"]], h["score"]) for h in hits
                      if h["vacancy_id"] in by_id and not by_id[h["vacancy_id"]].is_expired(now)][:RESULTS]
        log.info("Recomendação para %s: %d vaga(s) para a IA avaliar", actor.email, len(candidates))
        return Search(saved_resume_id, candidates, text[:MAX_RESUME_CHARS], existing_id=existing_id, filters=filters,
                      preferences=preferences)

    async def stream(self, actor: User, search: Search,
                     apply_all: bool = False) -> AsyncIterator[Progress | Batch | Finished]:
        """Avalia de BATCH_SIZE em BATCH_SIZE e entrega as aprovadas de cada lote. Se quem consome parar no meio
        (a pessoa fechou a tela), as tarefas em andamento são canceladas e nada vai para o cache."""
        total = len(search.candidates)
        applied = {r.vacancy_id for r in await self.resumes.find_by_user_id(actor.id)}
        approved: list[Recommendation] = []
        unevaluated = 0
        if search.existing_id is not None:
            yield Existing(search.existing_id)
        yield Progress(0, total)

        async for event in self._evaluated(search):
            if isinstance(event, Progress):
                yield event
                continue
            for (vacancy, _), error in event.failed:
                unevaluated += 1
                log.error("Vaga %s não avaliada para %s: %r", vacancy.id, actor.email, error)
            items = []
            for vacancy, score in event.approved:
                if vacancy.id in applied:
                    items.append(Recommendation(vacancy, score, "already"))
                elif apply_all:
                    items.append(await self._apply(actor, vacancy, score, search.saved_resume_id))
                else:
                    items.append(Recommendation(vacancy, score, "open"))
            approved.extend(items)
            yield Batch(items, event.done, total)

        if not search.cached and not unevaluated:
            await self.cache.cache_list_set(cache_key(actor.id, search.saved_resume_id, search.filters, search.preferences),
                                            [{"id": r.vacancy.id, "score": r.score} for r in approved], CACHE_TTL)
        if not unevaluated:  # com erro da IA, a busca salva fica como estava
            await self.history.publish(actor.id, SearchType.VACANCY, search.saved_resume_id,
                                       [{"vacancy_id": r.vacancy.id, "score": r.score} for r in approved])
        yield Finished(sum(r.status == "sent" for r in approved), sum(r.status == "failed" for r in approved),
                       unevaluated, search.cached)

    async def saved_searches(self, actor: User) -> list[tuple]:
        """(busca, currículo usado, quantas vagas), da mais recente para a mais antiga."""
        found = []
        for search in await self.history.list(actor.id, SearchType.VACANCY):
            resume = await self.saved.find_by_id(search.saved_resume_id)
            if resume is not None:
                found.append((search, resume, len(await self.history.items(search))))
        return found

    async def delete_search(self, actor: User, search_id: int) -> None:
        await self.history.delete(actor.id, SearchType.VACANCY, search_id)

    async def saved_search(self, actor: User, search_id: int) -> list[Recommendation]:
        """As vagas guardadas numa busca, sem as apagadas ou encerradas."""
        search = await self.history.get(actor.id, SearchType.VACANCY, search_id)
        rows = await self.history.items(search)
        applied = {r.vacancy_id for r in await self.resumes.find_by_user_id(actor.id)}
        found = await self._from_cache([{"id": r.vacancy_id, "score": r.score} for r in rows])
        return sorted((Recommendation(v, score, "already" if v.id in applied else "open") for v, score in found),
                      key=lambda r: r.score, reverse=True)

    async def _evaluated(self, search: Search) -> AsyncIterator[Progress | Evaluated]:
        total = len(search.candidates)
        if search.cached:  # o que vem do cache já foi avaliado: sai de uma vez
            if total:
                yield Evaluated(search.candidates, [], total, total)
            return

        async def evaluate(candidate) -> bool:
            vacancy = candidate[0]
            return await ask_match(self.agent, match_input(search.resume_text, vacancy, search.preferences), PROMPTS, f"Vaga {vacancy.id}")

        async for event in evaluate_in_batches(search.candidates, evaluate):
            yield event

    async def _read(self, saved_resume_id: int) -> str:
        file = await self.saved.find_file(saved_resume_id)
        if file is None:
            raise ex.NotFound("Currículo salvo não encontrado.")
        type_ = self.extractor.detect(file[0])
        if type_ is None:
            raise ex.Invalid("O currículo precisa ser PDF ou DOCX.")
        text = await asyncio.to_thread(self.extractor.extract, file[0], type_)
        if not text.strip():
            raise ex.Unprocessable("Não encontrei texto nesse currículo. Se for um PDF escaneado, envie outro.")
        return text

    async def _from_cache(self, items: list) -> list[tuple[Vacancy, float]]:
        """As vagas guardadas, sem as que foram apagadas ou encerradas nesse meio tempo."""
        now, found = self.clock(), []
        for item in items:
            vacancy = await self.vacancies.find_by_id(item["id"])
            if vacancy is not None and not vacancy.is_expired(now):
                found.append((vacancy, item["score"]))
        return found

    async def _apply(self, actor: User, vacancy: Vacancy, score: float, saved_resume_id: int) -> Recommendation:
        try:
            async with self.guard.track(RESUME, ExecutionType.INSERT) as run:
                created = await self.resume_service.submit(actor, vacancy.id, None, None, saved_resume_id)
                await run.target(created.id)
            return Recommendation(vacancy, score, "sent")
        except ex.Conflict:
            return Recommendation(vacancy, score, "already")
        except ex.AppException as e:
            log.warning("Candidatura automática à vaga %s recusada: %s", vacancy.id, e.message)
            return Recommendation(vacancy, score, "failed", e.message)
        except Exception as e:  # noqa: BLE001
            log.warning("Candidatura automática à vaga %s falhou: %r", vacancy.id, e)
            return Recommendation(vacancy, score, "failed", "Não foi possível enviar agora.")
