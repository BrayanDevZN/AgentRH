"""Convites de vaga: a empresa convida um candidato (pelo currículo salvo dele) e ele aceita ou recusa. Aceitar é se
candidatar à vaga com aquele currículo."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from rhhub.domain import exceptions as ex
from rhhub.domain.models import CompanyPermission, InviteStatus, User, VacancyInvite

log = logging.getLogger(__name__)


class VacancyInviteService:
    def __init__(self, invites, saved, vacancies, resumes, resume_service, access, notifier,
                 clock=lambda: datetime.now(timezone.utc)):
        self.invites, self.saved, self.vacancies, self.resumes = invites, saved, vacancies, resumes
        self.resume_service, self.access, self.notifier, self.clock = resume_service, access, notifier, clock

    async def invite(self, actor: User, vacancy_id: int | None, saved_resume_id: int | None) -> VacancyInvite:
        if vacancy_id is None or saved_resume_id is None:
            raise ex.Invalid("Informe a vaga e o currículo.")
        vacancy = await self.vacancies.find_by_id(vacancy_id)
        if vacancy is None:
            raise ex.NotFound("Vaga não encontrada.")
        await self.access.require(actor, vacancy.company_id, CompanyPermission.RESUMES,
                                  "Você não pode convidar candidatos para essa empresa.")
        if vacancy.is_expired(self.clock()):
            raise ex.Unprocessable("Essa vaga já foi encerrada.")
        saved = await self.saved.find_by_id(saved_resume_id)
        if saved is None:
            raise ex.NotFound("Currículo não encontrado.")
        if saved.user_id == actor.id:
            raise ex.Invalid("Você não pode convidar a si mesmo.")
        if await self.resumes.exists_by_user_id_and_vacancy_id(saved.user_id, vacancy_id):
            raise ex.Conflict("Esse candidato já se candidatou a essa vaga.")
        created = await self.invites.create(VacancyInvite(None, vacancy_id, saved.user_id, saved.id, actor.id))
        company = f" na {vacancy.company_name}" if vacancy.company_name else ""
        await self.notifier.user(saved.user_id, "Convite para uma vaga",
                                 f"Você foi convidado para a vaga {vacancy.name}{company}. Veja e responda.",
                                 "/convites")
        return created

    async def list_mine(self, actor: User) -> list[VacancyInvite]:
        return await self.invites.find_by_user(actor.id)

    async def pending_count(self, actor: User) -> int:
        return await self.invites.count_pending(actor.id)

    async def accept(self, actor: User, id_: int) -> VacancyInvite:
        invite = await self._pending(actor, id_)
        if invite.saved_resume_id is None:
            raise ex.Unprocessable("O currículo desse convite foi excluído. Candidate-se pela própria vaga.")
        try:
            await self.resume_service.submit(actor, invite.vacancy_id, None, None, invite.saved_resume_id)
        except ex.Conflict:  # já tinha se candidatado: o convite só é dado como aceito
            log.info("Convite %s aceito, mas o usuário já era candidato da vaga", id_)
        return await self.invites.set_status(id_, InviteStatus.ACCEPTED)

    async def decline(self, actor: User, id_: int) -> VacancyInvite:
        await self._pending(actor, id_)
        return await self.invites.set_status(id_, InviteStatus.DECLINED)

    async def _pending(self, actor: User, id_: int) -> VacancyInvite:
        invite = await self.invites.find_by_id(id_)
        if invite is None or invite.user_id != actor.id:
            raise ex.NotFound("Convite não encontrado.")
        if invite.status != InviteStatus.PENDING:
            raise ex.Unprocessable("Esse convite já foi respondido.")
        return invite
