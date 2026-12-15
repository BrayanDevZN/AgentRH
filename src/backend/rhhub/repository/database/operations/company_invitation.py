"""Tabela company_invitations."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select

from ..models import Company, CompanyInvitation
from ..types import utcnow
from .base import BaseOperations
from .logged import operation
from .permissions import join_permissions


class CompanyInvitationOperations(BaseOperations):
    entity = "Convite de empresa"
    not_found_message = "Convite não encontrado."
    fk_message = "Empresa não encontrada"
    conflict_default = "Essa pessoa já foi convidada."

    @operation()
    async def create(self, company_id: int, email: str, permissions: str | Iterable,
                     invited_by: int | None) -> CompanyInvitation:
        invitation = CompanyInvitation(company_id=company_id, email=email.strip().lower(),
                                       permissions=join_permissions(permissions), invited_by=invited_by,
                                       created_at=utcnow())
        async with self.begin() as session:
            session.add(invitation)
            await session.flush()
        self.log.info("Convite criado: empresa=%s id=%s", company_id, invitation.id)
        return invitation

    @operation()
    async def find_by_id(self, id_: int) -> CompanyInvitation | None:
        async with self.begin() as session:
            return await session.get(CompanyInvitation, id_)

    @operation()
    async def find_by_email(self, email: str) -> list[CompanyInvitation]:
        async with self.begin() as session:
            query = select(CompanyInvitation).where(CompanyInvitation.email == email) \
                .order_by(CompanyInvitation.created_at.desc(), CompanyInvitation.id.desc())
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def find_by_email_with_company(self, email: str) -> list[tuple[CompanyInvitation, str]]:
        """Cada convite com o nome da empresa."""
        async with self.begin() as session:
            query = (select(CompanyInvitation, Company.name).join(Company, Company.id == CompanyInvitation.company_id)
                     .where(CompanyInvitation.email == email)
                     .order_by(CompanyInvitation.created_at.desc(), CompanyInvitation.id.desc()))
            return [(i, name) for i, name in (await session.execute(query)).all()]

    @operation()
    async def find_by_company(self, company_id: int) -> list[CompanyInvitation]:
        async with self.begin() as session:
            query = select(CompanyInvitation).where(CompanyInvitation.company_id == company_id) \
                .order_by(CompanyInvitation.created_at.desc(), CompanyInvitation.id.desc())
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def delete(self, id_: int) -> bool:
        return await self._delete_by_id(CompanyInvitation, id_)
