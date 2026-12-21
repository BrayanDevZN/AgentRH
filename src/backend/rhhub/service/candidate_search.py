"""Busca de candidatos: a empresa escolhe uma vaga, o sistema gera o embedding dela e procura, entre os currículos
salvos, os que mais combinam (vetor + reranking); a IA então confere, um a um, se o currículo serve para a vaga. Os
aprovados saem em lotes, na ordem do reranking. Quem tem a permissão `resumes` na empresa da vaga (e os admins) busca,
vê e convida.

A lista de aprovados fica 60 s no cache, e só é gravada quando a busca termina inteira e sem erro."""

from __future__ import annotations

import asyncio
import dataclasses
import hashlib
from collections.abc import AsyncIterator

import exceptions as ex
from logs import log as _log
from repository.database.models import SavedResume, SearchType, User, Vacancy

from .analyze import MAX_RESUME_CHARS
from .company import CompanyAccess
from .match import CACHE_TTL, Evaluated, Existing, Progress, ask_match, evaluate_in_batches
from .permissions import CompanyPermission
from .resume_choice import ResumeChooser

log = _log.getChild("service.candidate_search")

RESULTS = 20
MIN_SCORE = 0.2
CANDIDATES = 60
MAX_QUERY_CHARS = 2500
MAX_CONSIDERATIONS = 500
PROMPTS = ("candidate_match",)


@dataclasses.dataclass(frozen=True)
class CandidateHit:
    saved: SavedResume
    candidate_name: str | None
    score: float
    invite_status: str | None  # pending | accepted | declined, quando já foi convidado


@dataclasses.dataclass
class Candidate:
    """Uma pessoa na busca, com os currículos dela que apareceram. `chosen` é o que vai para a IA: com um só já vem
    preenchido; com mais de um, é escolhido dentro do lote (ver ResumeChooser)."""

    options: list[tuple[CandidateHit, str]]  # (currículo, texto); do cache o texto vem vazio
    chosen: CandidateHit | None = None

    def __post_init__(self):
        if len(self.options) == 1:
            self.chosen = self.options[0][0]


@dataclasses.dataclass(frozen=True)
class Search:
    """O que a busca já resolveu antes de começar a responder."""

    vacancy: Vacancy
    candidates: list[Candidate]  # uma por pessoa
    cached: bool = False
    existing_id: int | None = None  # busca já salva para essa vaga
    considerations: str | None = None  # o que quem busca prefere nos currículos; vai para a IA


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


def clean_considerations(raw: str | None) -> str | None:
    """Opcional: vazio vira None (e nada disso chega à IA)."""
    if raw is None or not raw.strip():
        return None
    value = " ".join(raw.split())
    if len(value) > MAX_CONSIDERATIONS:
        raise ex.Invalid(f"As considerações podem ter no máximo {MAX_CONSIDERATIONS} caracteres.")
    return value


def cache_key(user_id: int, vacancy_id: int, considerations: str | None = None) -> str:
    """Com considerações o resultado é outro: cada texto tem a sua chave."""
    key = f"match:candidates:{user_id}:{vacancy_id}"
    return key if considerations is None else f"{key}:{hashlib.sha1(considerations.encode()).hexdigest()[:12]}"


def match_input(vacancy: Vacancy, resume_text: str, considerations: str | None = None) -> str:
    """A vaga vem primeiro: é igual em todas as chamadas, e o servidor do modelo pode reaproveitar o começo."""
    job = f"JOB_DESCRIPTION:\nTitle: {vacancy.name}\n{vacancy.description}"
    if vacancy.requirements is not None:
        job += f"\n\nREQUIREMENTS:\n{vacancy.requirements}"
    if vacancy.responsibilities is not None:
        job += f"\n\nRESPONSIBILITIES:\n{vacancy.responsibilities}"
    if considerations is not None:
        job += f"\n\nRECRUITER_PREFERENCES:\n{considerations}"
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
        self.chooser = ResumeChooser(getattr(resume_vector_store, "reranker", None), agent)

    async def prepare(self, actor: User, vacancy_id: int, refresh: bool = False,
                      considerations: str | None = None) -> Search:
        """Tudo o que pode falhar com um status HTTP, antes de o stream começar: confere a permissão, olha o cache e,
        sem ele, faz a busca por similaridade com reranking e lê os currículos encontrados."""
        considerations = clean_considerations(considerations)
        vacancy = await self.vacancies.find_by_id(vacancy_id)
        if vacancy is None:
            raise ex.NotFound("Vaga não encontrada.")
        await self.access.require(actor, vacancy.company_id, CompanyPermission.RESUMES,
                                  "Você não pode buscar candidatos para essa empresa.")

        existing = await self.history.find(actor.id, SearchType.RESUME, vacancy_id)
        existing_id = existing.id if existing else None
        cached = None if refresh else await self.cache.cache_list_get(cache_key(actor.id, vacancy_id, considerations))
        if cached is not None:
            found = await self._hits(actor, vacancy_id, cached)
            log.info("Busca de candidatos da vaga %s por %s: %d do cache", vacancy_id, actor.email, len(found))
            return Search(vacancy, [Candidate([(hit, "")]) for hit in found], cached=True, existing_id=existing_id,
                          considerations=considerations)

        hits = await self.store.query(vacancy_text(vacancy), limit=RESULTS * 2, min_score=MIN_SCORE,
                                      candidates=CANDIDATES)
        found = await self._hits(actor, vacancy_id, [{"id": h["saved_resume_id"], "score": h["score"]} for h in hits])
        by_person: dict[int, list[CandidateHit]] = {}  # a pessoa entra na posição do melhor currículo dela
        for hit in found:
            by_person.setdefault(hit.saved.user_id, []).append(hit)
        candidates: list[Candidate] = []
        for person in by_person.values():
            options = []
            for hit in person:
                text = await self._text(hit.saved.id)
                if text:
                    options.append((hit, text[:MAX_RESUME_CHARS]))
            if options:
                candidates.append(Candidate(options))
            if len(candidates) == RESULTS:
                break
        log.info("Busca de candidatos da vaga %s por %s: %d para a IA avaliar", vacancy_id, actor.email,
                 len(candidates))
        return Search(vacancy, candidates, existing_id=existing_id, considerations=considerations)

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
            for candidate, error in event.failed:
                unevaluated += 1
                log.error("Currículo %s não avaliado para a vaga %s: %r", candidate.options[0][0].saved.id,
                          search.vacancy.id, error)
            items = [candidate.chosen for candidate in event.approved]
            approved.extend(items)
            yield Batch(items, event.done, total)

        if not search.cached and not unevaluated:
            await self.cache.cache_list_set(cache_key(actor.id, search.vacancy.id, search.considerations),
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

    async def delete_search(self, actor: User, search_id: int) -> None:
        await self.history.delete(actor.id, SearchType.RESUME, search_id)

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

        async def evaluate(candidate: Candidate) -> bool:
            if candidate.chosen is None:  # a pessoa mandou mais de um currículo: fica o melhor para a vaga
                options = [(hit.saved.id, text) for hit, text in candidate.options]
                best = await self.chooser.choose(vacancy_text(search.vacancy), options, search.considerations)
                candidate.chosen = next(hit for hit, _ in candidate.options if hit.saved.id == best)
            text = next(t for hit, t in candidate.options if hit is candidate.chosen)
            return await ask_match(self.agent, match_input(search.vacancy, text, search.considerations), PROMPTS,
                                   f"Currículo {candidate.chosen.saved.id}")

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
