"""Busca de candidatos: a empresa escolhe uma vaga, o sistema gera o embedding dela e procura, entre os currículos
salvos, os que mais combinam. Quem tem a permissão `resumes` na empresa da vaga (e os admins) busca, vê e convida."""

from __future__ import annotations

import asyncio
import dataclasses

import exceptions as ex
from logs import log as _log
from repository.database.models import SavedResume, User, Vacancy

from .company import CompanyAccess
from .permissions import CompanyPermission

log = _log.getChild("service.candidate_search")

RESULTS = 20
MIN_SCORE = 0.2
CANDIDATES = 60
MAX_QUERY_CHARS = 2500


@dataclasses.dataclass(frozen=True)
class CandidateHit:
    saved: SavedResume
    candidate_name: str | None
    score: float
    invite_status: str | None  # pending | accepted | declined, quando já foi convidado


@dataclasses.dataclass(frozen=True)
class CandidateDetail:
    saved: SavedResume
    candidate_name: str | None
    content: str


def vacancy_text(v: Vacancy) -> str:
    parts = [v.name, v.description, v.requirements or "", v.responsibilities or ""]
    return "\n".join(p.strip() for p in parts if p and p.strip())[:MAX_QUERY_CHARS]


class CandidateSearchService:
    def __init__(self, resume_vector_store, saved_resume_aside, user_aside, vacancy_aside, resume_aside,
                 vacancy_invitation_aside, access: CompanyAccess, extractor):
        self.store, self.saved, self.users, self.vacancies = (resume_vector_store, saved_resume_aside, user_aside,
                                                              vacancy_aside)
        self.resumes, self.invites, self.access, self.extractor = (resume_aside, vacancy_invitation_aside, access,
                                                                   extractor)

    async def search(self, actor: User, vacancy_id: int) -> list[CandidateHit]:
        vacancy = await self.vacancies.find_by_id(vacancy_id)
        if vacancy is None:
            raise ex.NotFound("Vaga não encontrada.")
        await self.access.require(actor, vacancy.company_id, CompanyPermission.RESUMES,
                                  "Você não pode buscar candidatos para essa empresa.")
        hits = await self.store.query(vacancy_text(vacancy), limit=RESULTS * 2, min_score=MIN_SCORE,
                                      candidates=CANDIDATES)
        saved = {s.id: s for s in await self.saved.find_by_ids([h["saved_resume_id"] for h in hits])}
        applied = {r.user_id for r in await self.resumes.find_all(None, vacancy_id)}
        invited = {i.user_id: i.status.value for i in await self.invites.find_by_vacancy(vacancy_id)}
        names: dict[int, str | None] = {}
        found: list[CandidateHit] = []
        for hit in hits:  # a ordem do Qdrant (reranking) é mantida; `score` é a similaridade real
            item = saved.get(hit["saved_resume_id"])
            if item is None or item.user_id in applied or item.user_id == actor.id:
                continue
            if item.user_id not in names:
                user = await self.users.find_by_id(item.user_id)
                names[item.user_id] = user.name if user else None
            found.append(CandidateHit(item, names[item.user_id], hit["score"], invited.get(item.user_id)))
        log.info("Busca de candidatos da vaga %s por %s: %d resultado(s)", vacancy_id, actor.email,
                 min(len(found), RESULTS))
        return found[:RESULTS]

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
        file = await self.saved.find_file(saved_resume_id)
        user = await self.users.find_by_id(saved.user_id)
        content = ""
        type_ = self.extractor.detect(file[0]) if file else None
        if type_ is not None:
            try:
                content = await asyncio.to_thread(self.extractor.extract, file[0], type_)
            except ex.Unprocessable:
                content = ""
        return CandidateDetail(saved, user.name if user else None, content.strip())

    async def file(self, actor: User, saved_resume_id: int) -> tuple[bytes, str, str]:
        """(conteúdo, nome do arquivo, content type)."""
        await self._find(actor, saved_resume_id)
        file = await self.saved.find_file(saved_resume_id)
        if file is None:
            raise ex.NotFound("Currículo não encontrado.")
        return file
