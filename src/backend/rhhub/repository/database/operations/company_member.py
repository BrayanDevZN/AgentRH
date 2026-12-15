"""Tabela company_members."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import delete, select, update

import exceptions as ex

from ..models import CompanyMember, User
from ..types import utcnow
from .base import BaseOperations
from .logged import operation
from .permissions import join_permissions


class CompanyMemberOperations(BaseOperations):
    entity = "Membro da empresa"
    not_found_message = "Membro não encontrado"
    fk_message = "Empresa ou usuário não encontrados"
    conflict_default = "Essa pessoa já é membro da empresa."

    @operation()
    async def add(self, company_id: int, user_id: int, owner: bool, permissions: str | Iterable) -> CompanyMember:
        member = CompanyMember(company_id=company_id, user_id=user_id, owner=owner,
                               permissions=join_permissions(permissions), created_at=utcnow())
        async with self.begin() as session:
            session.add(member)
            await session.flush()
        self.log.info("Membro adicionado: empresa=%s usuário=%s dono=%s", company_id, user_id, owner)
        return member

    @operation()
    async def find(self, company_id: int, user_id: int) -> CompanyMember | None:
        async with self.begin() as session:
            query = select(CompanyMember).where(CompanyMember.company_id == company_id,
                                                CompanyMember.user_id == user_id)
            return (await session.execute(query)).scalar_one_or_none()

    @operation()
    async def find_by_company(self, company_id: int) -> list[CompanyMember]:
        async with self.begin() as session:
            query = select(CompanyMember).where(CompanyMember.company_id == company_id) \
                .order_by(CompanyMember.owner.desc(), CompanyMember.id)
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def find_by_company_with_users(self, company_id: int) -> list[tuple[CompanyMember, User]]:
        """Cada membro com o usuário dele (nome e e-mail), dono primeiro e depois por nome."""
        async with self.begin() as session:
            query = (select(CompanyMember, User).join(User, User.id == CompanyMember.user_id)
                     .where(CompanyMember.company_id == company_id).order_by(CompanyMember.owner.desc(), User.name))
            return [(m, u) for m, u in (await session.execute(query)).all()]

    @operation()
    async def find_by_user(self, user_id: int) -> list[CompanyMember]:
        async with self.begin() as session:
            query = select(CompanyMember).where(CompanyMember.user_id == user_id) \
                .order_by(CompanyMember.created_at, CompanyMember.id)
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def set_permissions(self, company_id: int, user_id: int, permissions: str | Iterable) -> None:
        async with self.begin() as session:
            result = await session.execute(
                update(CompanyMember).where(CompanyMember.company_id == company_id, CompanyMember.user_id == user_id)
                .values(permissions=join_permissions(permissions)))
        if result.rowcount == 0:
            self.log.warning("Permissões de membro inexistente: empresa=%s usuário=%s", company_id, user_id)
            raise ex.NotFound(self.not_found_message)
        self.log.info("Permissões atualizadas: empresa=%s usuário=%s", company_id, user_id)

    @operation()
    async def remove(self, company_id: int, user_id: int) -> bool:
        async with self.begin() as session:
            result = await session.execute(delete(CompanyMember).where(CompanyMember.company_id == company_id,
                                                                       CompanyMember.user_id == user_id))
        if result.rowcount == 0:
            self.log.warning("Membro inexistente: empresa=%s usuário=%s", company_id, user_id)
            raise ex.NotFound(self.not_found_message)
        self.log.info("Membro removido: empresa=%s usuário=%s", company_id, user_id)
        return True
