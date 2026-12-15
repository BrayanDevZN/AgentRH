"""Tabela vacancy_invitations."""

from __future__ import annotations

from ..database.models import InviteStatus, VacancyInvitation
from .base import BaseAside


class VacancyInvitationAside(BaseAside):
    table = "vacancy_invitation"
    model = VacancyInvitation

    async def find_by_id(self, id_: int) -> VacancyInvitation | None:
        return await self._cached_one(self.id_key(id_), lambda: self.ops.find_by_id(id_))

    async def find_by_user(self, user_id: int) -> list[VacancyInvitation]:
        return await self._cached_list(self.query_key("user", user_id), lambda: self.ops.find_by_user(user_id))

    async def find_by_vacancy(self, vacancy_id: int) -> list[VacancyInvitation]:
        return await self._cached_list(self.query_key("vacancy", vacancy_id),
                                       lambda: self.ops.find_by_vacancy(vacancy_id))

    async def count_pending(self, user_id: int) -> int:
        return await self._cached_value(self.query_key("pending", user_id), lambda: self.ops.count_pending(user_id))

    async def find_by_user_with_details(self, user_id: int):
        """Sem cache: linhas com junções (vaga, empresa, currículo)."""
        return await self.ops.find_by_user_with_details(user_id)

    async def find_by_vacancy_with_details(self, vacancy_id: int):
        """Sem cache: linhas com junções (vaga, empresa, currículo)."""
        return await self.ops.find_by_vacancy_with_details(vacancy_id)

    async def create(self, invite: VacancyInvitation) -> VacancyInvitation:
        return await self._create(lambda: self.ops.create(invite))

    async def set_status(self, id_: int, status: InviteStatus) -> VacancyInvitation:
        return await self._mutate(lambda: self.ops.set_status(id_, status))
