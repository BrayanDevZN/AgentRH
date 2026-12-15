"""Tabela vacancy_invitations."""

from __future__ import annotations

from sqlalchemy import func, select

import exceptions as ex

from ..models import Company, InviteStatus, SavedResume, Vacancy, VacancyInvitation
from ..types import utcnow
from .base import BaseOperations
from .logged import operation


def _details():
    """Convite + nome da vaga, empresa (id e nome) e título do currículo salvo."""
    return (select(VacancyInvitation, Vacancy.name.label("vacancy_name"), Vacancy.company_id.label("company_id"),
                   Company.name.label("company_name"), SavedResume.title.label("resume_title"))
            .join(Vacancy, Vacancy.id == VacancyInvitation.vacancy_id)
            .outerjoin(Company, Company.id == Vacancy.company_id)
            .outerjoin(SavedResume, SavedResume.id == VacancyInvitation.saved_resume_id))


class VacancyInvitationOperations(BaseOperations):
    entity = "Convite de vaga"
    not_found_message = "Convite não encontrado."
    fk_message = "Vaga ou candidato não encontrados"
    conflict_default = "Esse candidato já foi convidado para essa vaga."

    @operation()
    async def find_by_id(self, id_: int) -> VacancyInvitation | None:
        async with self.begin() as session:
            return await session.get(VacancyInvitation, id_)

    @operation()
    async def find_by_user(self, user_id: int) -> list[VacancyInvitation]:
        async with self.begin() as session:
            query = select(VacancyInvitation).where(VacancyInvitation.user_id == user_id) \
                .order_by(VacancyInvitation.created_at.desc(), VacancyInvitation.id.desc())
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def find_by_vacancy(self, vacancy_id: int) -> list[VacancyInvitation]:
        async with self.begin() as session:
            query = select(VacancyInvitation).where(VacancyInvitation.vacancy_id == vacancy_id)
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def find_by_user_with_details(self, user_id: int):
        """Linhas (convite, vacancy_name, company_id, company_name, resume_title), mais novas primeiro."""
        async with self.begin() as session:
            query = _details().where(VacancyInvitation.user_id == user_id) \
                .order_by(VacancyInvitation.created_at.desc(), VacancyInvitation.id.desc())
            return list((await session.execute(query)).all())

    @operation()
    async def find_by_vacancy_with_details(self, vacancy_id: int):
        """Mesmas linhas de `find_by_user_with_details`, para os convites de uma vaga."""
        async with self.begin() as session:
            return list((await session.execute(_details().where(VacancyInvitation.vacancy_id == vacancy_id))).all())

    @operation()
    async def count_pending(self, user_id: int) -> int:
        async with self.begin() as session:
            query = select(func.count()).select_from(VacancyInvitation).where(
                VacancyInvitation.user_id == user_id, VacancyInvitation.status == InviteStatus.PENDING)
            return (await session.execute(query)).scalar_one()

    @operation()
    async def create(self, invite: VacancyInvitation) -> VacancyInvitation:
        async with self.begin() as session:
            session.add(invite)
            await session.flush()
        self.log.info("Convite de vaga criado: id=%s vaga=%s candidato=%s", invite.id, invite.vacancy_id,
                      invite.user_id)
        return invite

    @operation()
    async def set_status(self, id_: int, status: InviteStatus) -> VacancyInvitation:
        async with self.begin() as session:
            invite = await session.get(VacancyInvitation, id_)
            if invite is None:
                self.log.warning("Convite de vaga %s não existe: nada a atualizar", id_)
                raise ex.NotFound(self.not_found_message)
            invite.status, invite.responded_at = status, utcnow()
        self.log.info("Convite de vaga %s: %s", id_, status.value)
        return invite
