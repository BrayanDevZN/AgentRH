"""Busca de candidatos: a empresa escolhe uma vaga, o sistema gera o embedding dela e procura, entre os currículos
salvos, os que mais combinam (vetor + reranking); a IA então confere, um a um, se o currículo serve para a vaga. Os
aprovados saem em lotes, na ordem do reranking. Quem tem a permissão `resumes` na empresa da vaga (e os admins) busca,
vê e convida.

A lista de aprovados fica 60 s no cache, e só é gravada quando a busca termina inteira e sem erro."""

from __future__ import annotations

import asyncio
import dataclasses
from collections.abc import AsyncIterator

import exceptions as ex
from logs import log as _log
from repository.database.models import SavedResume, SearchType, User, Vacancy

from .analyze import MAX_RESUME_CHARS
from .company import CompanyAccess
from .match import CACHE_TTL, Evaluated, Existing, Progress, ask_match, evaluate_in_batches
from .permissions import CompanyPermission

log = _log.getChild("service.candidate_search")

RESULTS = 20
MIN_SCORE = 0.2
CANDIDATES = 60
MAX_QUERY_CHARS = 2500
PROMPTS = ("candidate_match",)


@dataclasses.dataclass(frozen=True)
class CandidateHit:
    saved: SavedResume
    candidate_name: str | None
    score: float
    invite_status: str | None  # pending | accepted | declined, quando já foi convidado


@dataclasses.dataclass(frozen=True)
class Search:
    """O que a busca já resolveu antes de começar a responder."""

    vacancy: Vacancy
    candidates: list[tuple[CandidateHit, str]]  # (candidato, texto do currículo); do cache o texto vem vazio
    cached: bool = False
    existing_id: int | None = None  # busca já salva para essa vaga


@dataclasses.dataclass(frozen=True)
class Batch:
    items: list[CandidateHit]
    done: int
    total: int


@dataclasses.dataclass(frozen=True)
class Finished:
    unevaluated: int  # currículos que a IA não conseguiu avaliar (erro, não recusa)
    cached: bool


@dataclasses.dataclass(frozen=True)
class CandidateDetail:
    saved: SavedResume
    candidate_name: str | None
    content: str


def cache_key(user_id: int, vacancy_id: int) -> str:
    return f"match:candidates:{user_id}:{vacancy_id}"


def match_input(vacancy: Vacancy, resume_text: str) -> str:
    """A vaga vem primeiro: é igual em todas as chamadas, e o servidor do modelo pode reaproveitar o começo."""
    job = f"JOB_DESCRIPTION:\nTitle: {vacancy.name}\n{vacancy.description}"
    if vacancy.requirements is not None:
        job += f"\n\nREQUIREMENTS:\n{vacancy.requirements}"
    if vacancy.responsibilities is not None:
        job += f"\n\nRESPONSIBILITIES:\n{vacancy.responsibilities}"
    return f"{job}\n\nCANDIDATE_RESUME:\n{resume_text}"


def vacancy_text(v: Vacancy) -> str:
    parts = [v.name, v.description, v.requirements or "", v.responsibilities or ""]
    return "\n".join(p.strip() for p in parts if p and p.strip())[:MAX_QUERY_CHARS]


class CandidateSearchService:
    def __init__(self, resume_vector_store, saved_resume_aside, user_aside, vacancy_aside, resume_aside,
                 vacancy_invitation_aside, access: CompanyAccess, extractor, agent, cache, history):
        self.store, self.saved, self.users, self.vacancies = (resume_vector_store, saved_resume_aside, user_aside,
                                                              vacancy_aside)
        self.resumes, self.invites, self.access, self.extractor = (resume_aside, vacancy_invitation_aside, access,
                                                                   extractor)
        self.agent, self.cache = agent, cache
        self.history = history

    async def prepare(self, actor: User, vacancy_id: int, refresh: bool = False) -> Search:
        """Tudo o que pode falhar com um status HTTP, antes de o stream começar: confere a permissão, olha o cache e,
        sem ele, faz a busca por similaridade com reranking e lê os currículos encontrados."""
        vacancy = await self.vacancies.find_by_id(vacancy_id)
        if vacancy is None:
            raise ex.NotFound("Vaga não encontrada.")
        await self.access.require(actor, vacancy.company_id, CompanyPermission.RESUMES,
                                  "Você não pode buscar candidatos para essa empresa.")

        existing = await self.history.find(actor.id, SearchType.RESUME, vacancy_id)
        existing_id = existing.id if existing else None
        cached = None if refresh else await self.cache.cache_list_get(cache_key(actor.id, vacancy_id))
        if cached is not None:
            found = await self._hits(actor, vacancy_id, cached)
            log.info("Busca de candidatos da vaga %s por %s: %d do cache", vacancy_id, actor.email, len(found))
            return Search(vacancy, [(hit, "") for hit in found], cached=True, existing_id=existing_id)

        hits = await self.store.query(vacancy_text(vacancy), limit=RESULTS * 2, min_score=MIN_SCORE,
                                      candidates=CANDIDATES)
        candidates: list[tuple[CandidateHit, str]] = []
        for hit in await self._hits(actor, vacancy_id,
                                    [{"id": h["saved_resume_id"], "score": h["score"]} for h in hits]):
            text = await self._text(hit.saved.id)
            if text:
                candidates.append((hit, text[:MAX_RESUME_CHARS]))
            if len(candidates) == RESULTS:
                break
        log.info("Busca de candidatos da vaga %s por %s: %d para a IA avaliar", vacancy_id, actor.email,
                 len(candidates))
        return Search(vacancy, candidates, existing_id=existing_id)

    async def stream(self, actor: User, search: Search) -> AsyncIterator[Progress | Batch | Finished]:
        total = len(search.candidates)
        approved: list[CandidateHit] = []
        unevaluated = 0
        if search.existing_id is not None:
            yield Existing(search.existing_id)
        yield Progress(0, total)

        async for event in self._evaluated(search):
            if isinstance(event, Progress):
                yield event
                continue
            for (hit, _), error in event.failed:
                unevaluated += 1
                log.error("Currículo %s não avaliado para a vaga %s: %r", hit.saved.id, search.vacancy.id, error)
            items = [hit for hit, _ in event.approved]
            approved.extend(items)
            yield Batch(items, event.done, total)

        if not search.cached and not unevaluated:
            await self.cache.cache_list_set(cache_key(actor.id, search.vacancy.id),
                                            [{"id": h.saved.id, "score": h.score} for h in approved], CACHE_TTL)
        if not unevaluated:  # com erro da IA, a busca salva fica como estava
            await self.history.publish(actor.id, SearchType.RESUME, search.vacancy.id,
                                       [{"saved_resume_id": h.saved.id, "score": h.score} for h in approved])
        yield Finished(unevaluated, search.cached)

    async def saved_searches(self, actor: User) -> list[tuple]:
        """(busca, vaga usada, quantos currículos), só das empresas em que a pessoa ainda pode ver currículos."""
        allowed = None if actor.is_admin else set(
            await self.access.company_ids_with(actor, CompanyPermission.RESUMES))
        found = []
        for search in await self.history.list(actor.id, SearchType.RESUME):
            vacancy = await self.vacancies.find_by_id(search.vacancy_id)
            if vacancy is not None and (allowed is None or vacancy.company_id in allowed):
                found.append((search, vacancy, len(await self.history.items(search))))
        return found

    async def saved_search(self, actor: User, search_id: int) -> list[CandidateHit]:
        search = await self.history.get(actor.id, SearchType.RESUME, search_id)
        vacancy = await self.vacancies.find_by_id(search.vacancy_id)
        if vacancy is None:
            raise ex.NotFound("Vaga não encontrada.")
        await self.access.require(actor, vacancy.company_id, CompanyPermission.RESUMES,
                                  "Você não pode buscar candidatos para essa empresa.")
        rows = sorted(await self.history.items(search), key=lambda r: r.score, reverse=True)
        return await self._hits(actor, vacancy.id, [{"id": r.saved_resume_id, "score": r.score} for r in rows])

    async def _evaluated(self, search: Search) -> AsyncIterator[Progress | Evaluated]:
        total = len(search.candidates)
        if search.cached:  # já avaliados: saem de uma vez
            if total:
                yield Evaluated(search.candidates, [], total, total)
            return

        async def evaluate(candidate) -> bool:
            hit, text = candidate
            return await ask_match(self.agent, match_input(search.vacancy, text), PROMPTS,
                                   f"Currículo {hit.saved.id}")

        async for event in evaluate_in_batches(search.candidates, evaluate):
            yield event

    async def _hits(self, actor: User, vacancy_id: int, items: list[dict]) -> list[CandidateHit]:
        """Mantém a ordem recebida e tira o que não existe mais, quem já se candidatou e o próprio usuário. O convite
        é conferido na hora, mesmo vindo do cache."""
        saved = {s.id: s for s in await self.saved.find_by_ids([i["id"] for i in items])}
        applied = {r.user_id for r in await self.resumes.find_all(None, vacancy_id)}
        invited = {i.user_id: i.status.value for i in await self.invites.find_by_vacancy(vacancy_id)}
        names: dict[int, str | None] = {}
        found: list[CandidateHit] = []
        for item in items:
            resume = saved.get(item["id"])
            if resume is None or resume.user_id in applied or resume.user_id == actor.id:
                continue
            if resume.user_id not in names:
                user = await self.users.find_by_id(resume.user_id)
                names[resume.user_id] = user.name if user else None
            found.append(CandidateHit(resume, names[resume.user_id], item["score"], invited.get(resume.user_id)))
        return found

    async def _text(self, saved_resume_id: int) -> str:
        """O texto do currículo, ou vazio quando não há o que ler."""
        file = await self.saved.find_file(saved_resume_id)
        type_ = self.extractor.detect(file[0]) if file else None
        if type_ is None:
            return ""
        try:
            return (await asyncio.to_thread(self.extractor.extract, file[0], type_)).strip()
        except ex.Unprocessable:
            log.warning("Currículo %s ilegível", saved_resume_id)
            return ""

    async def _require_reviewer(self, actor: User) -> None:
        if actor.is_admin or await self.access.company_ids_with(actor, CompanyPermission.RESUMES):
            return
        log.warning("%s tentou ver currículos sem permissão", actor.email)
        raise ex.Forbidden("Você não tem permissão para ver currículos.")

    async def _find(self, actor: User, saved_resume_id: int) -> SavedResume:
        await self._require_reviewer(actor)
        saved = await self.saved.find_by_id(saved_resume_id)
        if saved is None:
            raise ex.NotFound("Currículo não encontrado.")
        return saved

    async def detail(self, actor: User, saved_resume_id: int) -> CandidateDetail:
        saved = await self._find(actor, saved_resume_id)
        user = await self.users.find_by_id(saved.user_id)
        return CandidateDetail(saved, user.name if user else None, await self._text(saved_resume_id))

    async def file(self, actor: User, saved_resume_id: int) -> tuple[bytes, str, str]:
        """(conteúdo, nome do arquivo, content type)."""
        await self._find(actor, saved_resume_id)
        file = await self.saved.find_file(saved_resume_id)
        if file is None:
            raise ex.NotFound("Currículo não encontrado.")
        return file
