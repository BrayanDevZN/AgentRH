"""Tabela notifications."""

from __future__ import annotations

from sqlalchemy import func, select, update

import exceptions as ex

from ..models import Notification
from .base import BaseOperations
from .logged import operation


class NotificationOperations(BaseOperations):
    entity = "Aviso"
    not_found_message = "Aviso não encontrado"
    fk_message = "Usuário não encontrado"

    @operation()
    async def create(self, notification: Notification) -> Notification:
        async with self.begin() as session:
            session.add(notification)
            await session.flush()
        self.log.info("Aviso criado: id=%s usuário=%s", notification.id, notification.user_id)
        return notification

    @operation()
    async def find_by_user(self, user_id: int, limit: int) -> list[Notification]:
        async with self.begin() as session:
            query = select(Notification).where(Notification.user_id == user_id) \
                .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(max(limit, 0))
            return list((await session.execute(query)).scalars().all())

    @operation()
    async def count_unread(self, user_id: int) -> int:
        async with self.begin() as session:
            query = select(func.count()).select_from(Notification).where(
                Notification.user_id == user_id, Notification.is_read.is_(False))
            return (await session.execute(query)).scalar_one()

    @operation()
    async def mark_read(self, id_: int, user_id: int) -> bool:
        """Marca o aviso como lido. Levanta NotFound se ele não existe ou é de outro usuário."""
        async with self.begin() as session:
            result = await session.execute(update(Notification).where(
                Notification.id == id_, Notification.user_id == user_id).values(is_read=True))
        if result.rowcount == 0:
            self.log.warning("Aviso %s não encontrado para o usuário %s", id_, user_id)
            raise ex.NotFound(self.not_found_message)
        return True

    @operation()
    async def mark_all_read(self, user_id: int) -> int:
        """Marca todos como lidos e devolve quantos eram não lidos."""
        async with self.begin() as session:
            result = await session.execute(update(Notification).where(
                Notification.user_id == user_id, Notification.is_read.is_(False)).values(is_read=True))
        self.log.info("%d aviso(s) marcados como lidos (usuário=%s)", result.rowcount, user_id)
        return result.rowcount
