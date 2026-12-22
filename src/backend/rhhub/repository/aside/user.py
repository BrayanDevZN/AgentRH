"""Tabela users. A senha (hash) e o id do Google nunca vão para o cache."""

from __future__ import annotations

import uuid

from ..database.models import User
from .base import BaseAside, digest


class UserAside(BaseAside):
    table = "user"
    model = User
    exclude = ("password", "google_sub")
    # apagar um usuário leva junto (ou altera) dados de várias tabelas
    cascade = ("cache:user_photo:", "cache:resume:", "cache:saved_resume:", "cache:notification:",
               "cache:company_member:", "cache:company_invitation:", "cache:company:", "cache:vacancy:",
               "cache:vacancy_invitation:", "cache:conversation:", "cache:chat:", "cache:chat_file:")

    def _identity_key(self, public_id: uuid.UUID) -> str:
        return self.key("identity", public_id)

    # ---- ler, com cache: só o que não traz credenciais
    async def find_identity_by_public_id(self, public_id: uuid.UUID) -> User | None:
        """Quem está logado, sem senha nem id do Google (é o que fica no cache)."""
        return await self._cached_one(self._identity_key(public_id), lambda: self.ops.find_by_public_id(public_id),
                                      transform=self._strip)

    async def exists_by_email(self, email: str) -> bool:
        return await self._cached_value(self.query_key("exists_email", digest(email)),
                                        lambda: self.ops.exists_by_email(email))

    async def exists_by_cpf(self, cpf: str) -> bool:
        return await self._cached_value(self.query_key("exists_cpf", digest(cpf)),
                                        lambda: self.ops.exists_by_cpf(cpf))

    async def exists_admin(self) -> bool:
        return await self._cached_value(self.query_key("exists_admin"), self.ops.exists_admin)

    # ---- ler, sem cache: trazem a senha (hash) ou o id do Google
    async def find_by_id(self, id_: int) -> User | None:
        return await self.ops.find_by_id(id_)

    async def find_by_public_id(self, public_id: uuid.UUID) -> User | None:
        return await self.ops.find_by_public_id(public_id)

    async def find_by_email(self, email: str) -> User | None:
        return await self.ops.find_by_email(email)

    async def find_by_google_sub(self, sub: str) -> User | None:
        return await self.ops.find_by_google_sub(sub)

    async def find_first_admin(self) -> User | None:
        return await self.ops.find_first_admin()

    async def find_all(self) -> list[User]:
        return await self.ops.find_all()

    # ---- escrever
    async def save(self, user: User) -> User:
        """Cria (sem id) ou atualiza (com id)."""
        if user.id is None:
            return await self._create(lambda: self.ops.save(user), key_of=lambda u: self._identity_key(u.public_id))
        return await self._mutate(lambda: self.ops.save(user))

    async def delete_by_public_id(self, public_id: uuid.UUID) -> bool:
        return await self._mutate(lambda: self.ops.delete_by_public_id(public_id), also=self.cascade)
