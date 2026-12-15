"""Decoradores de cache dos repositórios (cache-aside). Ligados por CACHE_ENABLED (padrão: ligado).

- usuário: só a identidade de quem está logado (lida em toda requisição autenticada), sem credenciais;
- vagas: a lista e cada uma por id; criar/apagar candidatura também invalida (muda o contador de candidatos);
- avisos do sino: lista e contador de não lidos por usuário;
- candidaturas NÃO são guardadas (o status muda o tempo todo e o arquivo é grande).
"""

from __future__ import annotations

import uuid

from rhhub.domain.models import Notification, Resume, ResumeStatus, User, Vacancy
from rhhub.infra.cache import query_cache as qc
from rhhub.infra.cache.query_cache import QueryCache


class _Delegate:
    """Repassa para o repositório de origem tudo o que o decorador não altera."""

    def __init__(self, db, cache: QueryCache):
        self._db = db
        self._cache = cache

    def __getattr__(self, name):
        return getattr(self._db, name)


class CachedUserRepository(_Delegate):
    async def find_identity_by_public_id(self, public_id: uuid.UUID) -> User | None:
        return await self._cache.one(qc.user_identity_key(public_id), qc.LONG, qc.decode_user,
                                     lambda: self._db.find_identity_by_public_id(public_id))

    async def save(self, user: User) -> User:
        saved = await self._db.save(user)
        await self._cache.evict(qc.user_identity_key(saved.public_id))
        return saved

    async def delete_by_public_id(self, public_id: uuid.UUID) -> None:
        user = await self._db.find_by_public_id(public_id)
        await self._db.delete_by_public_id(public_id)
        await self._cache.evict(qc.user_identity_key(public_id))
        # a conta leva as candidaturas e os avisos junto: muda o contador de candidatos das vagas
        await self._cache.evict_prefix(qc.VACANCY_PREFIX)
        if user is not None:
            await self._cache.evict_prefix(qc.notification_prefix(user.id))


class CachedVacancyRepository(_Delegate):
    async def find_by_id(self, id_: int) -> Vacancy | None:
        return await self._cache.one(qc.vacancy_key(id_), qc.LONG, qc.decode_vacancy,
                                     lambda: self._db.find_by_id(id_))

    async def find_all(self) -> list[Vacancy]:
        return await self._cache.list(qc.VACANCY_ALL, qc.LONG, qc.decode_vacancy, self._db.find_all)

    async def save(self, vacancy: Vacancy) -> Vacancy:
        saved = await self._db.save(vacancy)
        await self._cache.evict_prefix(qc.VACANCY_PREFIX)
        return saved

    async def delete_by_id(self, id_: int) -> None:
        await self._db.delete_by_id(id_)
        await self._cache.evict_prefix(qc.VACANCY_PREFIX)

    async def invalidate(self) -> None:
        """Trocar a foto muda has_photo, que mora no cache das vagas."""
        await self._cache.evict_prefix(qc.VACANCY_PREFIX)


class CachedResumeRepository(_Delegate):
    async def create(self, resume: Resume, file: bytes) -> Resume:
        saved = await self._db.create(resume, file)
        await self._cache.evict_prefix(qc.VACANCY_PREFIX)
        return saved

    async def delete_by_id(self, id_: int) -> None:
        await self._db.delete_by_id(id_)
        await self._cache.evict_prefix(qc.VACANCY_PREFIX)

    async def find_all(self, status: ResumeStatus | None = None, vacancy_id: int | None = None):
        return await self._db.find_all(status, vacancy_id)


class CachedNotificationRepository(_Delegate):
    async def find_by_user(self, user_id: int, limit: int) -> list[Notification]:
        return await self._cache.list(qc.notification_list_key(user_id, limit), qc.SHORT, qc.decode_notification,
                                      lambda: self._db.find_by_user(user_id, limit))

    async def count_unread(self, user_id: int) -> int:
        return await self._cache.one(qc.notification_unread_key(user_id), qc.SHORT, int,
                                     lambda: self._db.count_unread(user_id))

    async def create(self, notification: Notification) -> Notification:
        saved = await self._db.create(notification)
        await self._cache.evict_prefix(qc.notification_prefix(saved.user_id))
        return saved

    async def mark_read(self, id_: int, user_id: int) -> bool:
        found = await self._db.mark_read(id_, user_id)
        await self._cache.evict_prefix(qc.notification_prefix(user_id))
        return found

    async def mark_all_read(self, user_id: int) -> None:
        await self._db.mark_all_read(user_id)
        await self._cache.evict_prefix(qc.notification_prefix(user_id))
