"""Tabela saved_resumes. O arquivo e o texto do currículo nunca vão para o cache."""

from __future__ import annotations

from ..database.models import SavedResume
from .base import BaseAside


class SavedResumeAside(BaseAside):
    table = "saved_resume"
    model = SavedResume
    exclude = ("file", "pages")
    cascade = ("cache:vacancy_invitation:",)  # o convite perde a referência ao currículo apagado

    async def find_by_user(self, user_id: int) -> list[SavedResume]:
        return await self._cached_list(self.query_key("user", user_id), lambda: self.ops.find_by_user(user_id))

    async def find_by_id(self, id_: int) -> SavedResume | None:
        return await self._cached_one(self.id_key(id_), lambda: self.ops.find_by_id(id_))

    async def find_by_ids(self, ids: list[int]) -> list[SavedResume]:
        key = self.query_key("ids", ",".join(str(i) for i in sorted(set(ids))))
        return await self._cached_list(key, lambda: self.ops.find_by_ids(ids))

    async def all_ids(self) -> set[int]:
        return await self._cached_value(self.query_key("all_ids"), self.ops.all_ids, post=set)

    async def count_by_user(self, user_id: int) -> int:
        return await self._cached_value(self.query_key("count", user_id), lambda: self.ops.count_by_user(user_id))

    async def find_file(self, id_: int) -> tuple[bytes, str, str] | None:
        """Sem cache: é o arquivo inteiro."""
        return await self.ops.find_file(id_)

    async def find_source(self, id_: int) -> tuple[str | None, str | None] | None:
        """Sem cache: é o conteúdo do currículo."""
        return await self.ops.find_source(id_)

    async def create(self, saved: SavedResume) -> SavedResume:
        return await self._create(lambda: self.ops.create(saved))

    async def rename(self, id_: int, title: str) -> SavedResume:
        return await self._mutate(lambda: self.ops.rename(id_, title), also=self.cascade)

    async def replace_file(self, id_: int, content: bytes, file_name: str, content_type: str,
                           pages: str | None = None, color: str | None = None) -> SavedResume:
        return await self._mutate(lambda: self.ops.replace_file(id_, content, file_name, content_type, pages, color),
                                  also=self.cascade)

    async def delete_by_id(self, id_: int) -> bool:
        return await self._mutate(lambda: self.ops.delete_by_id(id_), also=self.cascade)
