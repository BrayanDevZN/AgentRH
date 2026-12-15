"""Tabela company_members."""

from __future__ import annotations

from collections.abc import Iterable

from ..database.models import CompanyMember, User
from .base import BaseAside

COMPANY_COUNTS = ("cache:company:q:",)  # o número de membros da empresa muda


class CompanyMemberAside(BaseAside):
    table = "company_member"
    model = CompanyMember

    async def find(self, company_id: int, user_id: int) -> CompanyMember | None:
        return await self._cached_one(self.key("find", company_id, user_id), lambda: self.ops.find(company_id, user_id))

    async def find_by_company(self, company_id: int) -> list[CompanyMember]:
        return await self._cached_list(self.query_key("company", company_id),
                                       lambda: self.ops.find_by_company(company_id))

    async def find_by_user(self, user_id: int) -> list[CompanyMember]:
        return await self._cached_list(self.query_key("user", user_id), lambda: self.ops.find_by_user(user_id))

    async def find_by_company_with_users(self, company_id: int) -> list[tuple[CompanyMember, User]]:
        """Sem cache: devolve pares (membro, usuário), e o usuário traz credenciais."""
        return await self.ops.find_by_company_with_users(company_id)

    async def add(self, company_id: int, user_id: int, owner: bool, permissions: str | Iterable) -> CompanyMember:
        return await self._create(lambda: self.ops.add(company_id, user_id, owner, permissions),
                                  key_of=lambda m: self.key("find", m.company_id, m.user_id), also=COMPANY_COUNTS)

    async def set_permissions(self, company_id: int, user_id: int, permissions: str | Iterable) -> None:
        await self._mutate(lambda: self.ops.set_permissions(company_id, user_id, permissions))

    async def remove(self, company_id: int, user_id: int) -> bool:
        return await self._mutate(lambda: self.ops.remove(company_id, user_id), also=COMPANY_COUNTS)
