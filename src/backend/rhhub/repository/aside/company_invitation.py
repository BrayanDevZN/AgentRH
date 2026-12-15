"""Tabela company_invitations."""

from __future__ import annotations

from collections.abc import Iterable

from ..database.models import CompanyInvitation
from .base import BaseAside, digest


class CompanyInvitationAside(BaseAside):
    table = "company_invitation"
    model = CompanyInvitation

    async def find_by_id(self, id_: int) -> CompanyInvitation | None:
        return await self._cached_one(self.id_key(id_), lambda: self.ops.find_by_id(id_))

    async def find_by_email(self, email: str) -> list[CompanyInvitation]:
        return await self._cached_list(self.query_key("email", digest(email)), lambda: self.ops.find_by_email(email))

    async def find_by_company(self, company_id: int) -> list[CompanyInvitation]:
        return await self._cached_list(self.query_key("company", company_id),
                                       lambda: self.ops.find_by_company(company_id))

    async def find_by_email_with_company(self, email: str):
        """Sem cache: devolve pares (convite, nome da empresa)."""
        return await self.ops.find_by_email_with_company(email)

    async def create(self, company_id: int, email: str, permissions: str | Iterable,
                     invited_by: int | None) -> CompanyInvitation:
        return await self._create(lambda: self.ops.create(company_id, email, permissions, invited_by))

    async def delete(self, id_: int) -> bool:
        return await self._mutate(lambda: self.ops.delete(id_))
