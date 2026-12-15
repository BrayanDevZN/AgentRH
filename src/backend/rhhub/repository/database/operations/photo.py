"""Foto de usuário, empresa ou vaga: a mesma estrutura. Cada tabela define `model` e `key` (coluna do dono)."""

from __future__ import annotations

import exceptions as ex

from ..types import IMAGE_TYPES, utcnow
from .base import BaseOperations
from .logged import operation


class PhotoOperations(BaseOperations):
    model = None
    key = ""

    @operation()
    async def save(self, owner_id: int, content: bytes, content_type: str):
        """Grava ou troca a foto do dono."""
        if not content:
            self.log.warning("Foto vazia recusada (dono %s)", owner_id)
            raise ex.Invalid("A imagem está vazia")
        if content_type not in IMAGE_TYPES:
            self.log.warning("Tipo de imagem recusado: %s", content_type)
            raise ex.Invalid("Use uma imagem JPEG, PNG ou WebP")
        async with self.begin() as session:
            photo = await session.get(self.model, owner_id)
            if photo is None:
                photo = self.model(**{self.key: owner_id}, content=content, content_type=content_type)
                session.add(photo)
            else:
                photo.content, photo.content_type, photo.updated_at = content, content_type, utcnow()
        self.log.info("Foto gravada (%s=%s, %d bytes)", self.key, owner_id, len(content))
        return photo

    @operation()
    async def find(self, owner_id: int):
        async with self.begin() as session:
            return await session.get(self.model, owner_id)

    @operation()
    async def exists(self, owner_id: int) -> bool:
        async with self.begin() as session:
            return await session.get(self.model, owner_id) is not None

    @operation()
    async def delete(self, owner_id: int) -> bool:
        """Apaga a foto. Levanta NotFound se o dono não tem foto."""
        async with self.begin() as session:
            photo = await session.get(self.model, owner_id)
            if photo is None:
                raise ex.NotFound(f"{self.entity}: não há foto para apagar")
            await session.delete(photo)
        return True
