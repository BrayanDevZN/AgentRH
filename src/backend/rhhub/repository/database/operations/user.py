"""Tabela users."""

from __future__ import annotations

import uuid

from sqlalchemy import select

import exceptions as ex

from ..models import Role, User
from .base import BaseOperations
from .logged import operation


class UserOperations(BaseOperations):
    entity = "Usuário"
    not_found_message = "Usuário não encontrado"
    conflict_default = "Usuário já existe"

    def conflict_message(self, detail: str) -> str:
        if "email" in detail:
            return "E-mail já cadastrado"
        if "cpf" in detail:
            return "CPF já cadastrado"
        if "google_sub" in detail:
            return "Conta Google já vinculada"
        return self.conflict_default

    async def _one(self, *where) -> User | None:
        async with self.begin() as session:
            return (await session.execute(select(User).where(*where).limit(1))).scalar_one_or_none()

    @operation()
    async def find_by_id(self, id_: int) -> User | None:
        return await self._one(User.id == id_)

    @operation()
    async def find_by_public_id(self, public_id: uuid.UUID) -> User | None:
        return await self._one(User.public_id == public_id)

    @operation()
    async def find_by_email(self, email: str) -> User | None:
        return await self._one(User.email == email)

    @operation()
    async def find_by_google_sub(self, sub: str) -> User | None:
        return await self._one(User.google_sub == sub)

    @operation()
    async def find_first_admin(self) -> User | None:
        async with self.begin() as session:
            query = select(User).where(User.role == Role.ADMIN).order_by(User.id).limit(1)
            return (await session.execute(query)).scalar_one_or_none()

    @operation()
    async def exists_by_email(self, email: str) -> bool:
        return await self._one(User.email == email) is not None

    @operation()
    async def exists_by_cpf(self, cpf: str) -> bool:
        return await self._one(User.cpf == cpf) is not None

    @operation()
    async def exists_admin(self) -> bool:
        return await self._one(User.role == Role.ADMIN) is not None

    @operation()
    async def find_all(self) -> list[User]:
        async with self.begin() as session:
            return list((await session.execute(select(User).order_by(User.id))).scalars().all())

    @operation()
    async def save(self, user: User) -> User:
        """Cria (sem id) ou atualiza (com id)."""
        async with self.begin() as session:
            return await self._save(session, user, User)

    @operation()
    async def delete_by_public_id(self, public_id: uuid.UUID) -> bool:
        async with self.begin() as session:
            user = (await session.execute(select(User).where(User.public_id == public_id))).scalar_one_or_none()
            if user is not None:
                await session.delete(user)
        if user is None:
            self.log.warning("Exclusão de usuário inexistente: %s", public_id)
            raise ex.NotFound(self.not_found_message)
        self.log.info("Usuário apagado: id=%s", user.id)
        return True
