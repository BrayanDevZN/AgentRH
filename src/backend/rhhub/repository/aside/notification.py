"""Tabela notifications. Todas as chaves de um usuário ficam sob `cache:notification:<usuário>:`."""

from __future__ import annotations

from ..database.models import Notification
from .base import SHORT, BaseAside


class NotificationAside(BaseAside):
    table = "notification"
    model = Notification
    ttl = SHORT

    def _user_prefix(self, user_id: int) -> str:
        return self.key(user_id, "")

    async def find_by_user(self, user_id: int, limit: int) -> list[Notification]:
        return await self._cached_list(self.key(user_id, "list", limit), lambda: self.ops.find_by_user(user_id, limit))

    async def count_unread(self, user_id: int) -> int:
        return await self._cached_value(self.key(user_id, "unread"), lambda: self.ops.count_unread(user_id))

    async def create(self, notification: Notification) -> Notification:
        """Cria o aviso, guarda-o no cache e apaga a lista e o contador do usuário."""
        result = await self.ops.create(notification)
        await self.cache.cache_evict_prefix(self._user_prefix(result.user_id))
        await self._remember(self.key(result.user_id, "id", result.id), result)
        return result

    async def mark_read(self, id_: int, user_id: int) -> bool:
        return await self._mutate_user(user_id, lambda: self.ops.mark_read(id_, user_id))

    async def mark_all_read(self, user_id: int) -> int:
        return await self._mutate_user(user_id, lambda: self.ops.mark_all_read(user_id))

    async def _mutate_user(self, user_id: int, operation):
        """Atualizar: só o cache desse usuário é apagado (antes e depois), não o de todos."""
        prefix = self._user_prefix(user_id)
        await self.cache.cache_evict_prefix(prefix)
        result = await operation()
        await self.cache.cache_evict_prefix(prefix)
        return result
