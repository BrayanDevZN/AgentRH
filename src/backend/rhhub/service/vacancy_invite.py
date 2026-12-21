"""Convites de vaga: a empresa convida um candidato (pelo currículo salvo dele) e ele aceita ou recusa. Aceitar é se
candidatar à vaga com aquele currículo."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

import exceptions as ex
from logs import log as _log
from repository.database.models import InviteStatus, User, VacancyInvitation

from .company import CompanyAccess
from .permissions import CompanyPermission

log = _log.getChild("service.vacancy_invite")


@dataclass(frozen=True)
class InviteView:
    """O convite com o nome da vaga, da empresa e o título do currículo escolhido."""

    invite: VacancyInvitation
    vacancy_name: str | None
    company_id: int | None
    company_name: str | None
    resume_title: str | None


def _view(row) -> InviteView:
    return InviteView(row[0], row.vacancy_name, row.company_id, row.company_name, row.resume_title)


class VacancyInviteService:
    def __init__(self, vacancy_invitation_aside, saved_resume_aside, vacancy_aside, resume_aside, resume_service,
                 access: CompanyAccess, notifier, company_aside, clock=lambda: datetime.now(timezone.utc)):
        self.invites, self.saved, self.vacancies, self.resumes = (vacancy_invitation_aside, saved_resume_aside,
                                                                  vacancy_aside, resume_aside)
        self.resume_service, self.access, self.notifier, self.clock = resume_service, access, notifier, clock
        self.companies = company_aside

    async def invite(self, actor: User, vacancy_id: int | None, saved_resume_id: int | None) -> VacancyInvitation:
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
        created = await self.invites.create(VacancyInvitation(
            vacancy_id=vacancy_id, user_id=saved.user_id, saved_resume_id=saved.id, invited_by=actor.id,
            status=InviteStatus.PENDING))
        log.info("%s convidou o usuário %s para a vaga %s", actor.email, saved.user_id, vacancy_id)
        company = await self.companies.find_by_id(vacancy.company_id) if vacancy.company_id is not None else None
        suffix = f" na {company.name}" if company else ""
        await self.notifier.user(saved.user_id, "Convite para uma vaga",
                                 f"Você foi convidado para a vaga {vacancy.name}{suffix}. Veja e responda.",
                                 "/convites")
        return created

    async def list_mine(self, actor: User) -> list[InviteView]:
        return [_view(r) for r in await self.invites.find_by_user_with_details(actor.id)]

    async def pending_count(self, actor: User) -> int:
        return await self.invites.count_pending(actor.id)

    async def accept(self, actor: User, id_: int) -> VacancyInvitation:
        invite = await self._pending(actor, id_)
        if invite.saved_resume_id is None:
            raise ex.Unprocessable("O currículo desse convite foi excluído. Candidate-se pela própria vaga.")
        try:
            await self.resume_service.submit(actor, invite.vacancy_id, None, None, invite.saved_resume_id,
                                             invited=True)
        except ex.Conflict:  # já tinha se candidatado: o convite só é dado como aceito
            log.info("Convite %s aceito, mas o usuário já era candidato da vaga", id_)
        return await self.invites.set_status(id_, InviteStatus.ACCEPTED)

    async def decline(self, actor: User, id_: int) -> VacancyInvitation:
        await self._pending(actor, id_)
        log.info("%s recusou o convite %s", actor.email, id_)
        return await self.invites.set_status(id_, InviteStatus.DECLINED)

    async def _pending(self, actor: User, id_: int) -> VacancyInvitation:
        invite = await self.invites.find_by_id(id_)
        if invite is None or invite.user_id != actor.id:
            raise ex.NotFound("Convite não encontrado.")
        if invite.status != InviteStatus.PENDING:
            raise ex.Unprocessable("Esse convite já foi respondido.")
        return invite
