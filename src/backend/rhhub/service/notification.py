"""O sino do app: cada usuário lê e marca como lidos só os próprios avisos. Avisar nunca derruba o fluxo de origem."""

from __future__ import annotations

from dataclasses import dataclass

from logs import log as _log
from repository.database.models import Notification

log = _log.getChild("service.notification")
LIST_LIMIT = 30


@dataclass(frozen=True)
class Inbox:
    items: list[Notification]
    unread: int


class NotificationService:
    def __init__(self, notification_aside, user_aside):
        self.notifications, self.users = notification_aside, user_aside

    async def inbox(self, actor) -> Inbox:
        return Inbox(await self.notifications.find_by_user(actor.id, LIST_LIMIT),
                     await self.notifications.count_unread(actor.id))

    async def mark_read(self, actor, id_: int) -> bool:
        """Levanta NotFound se o aviso não existe ou é de outro usuário (a rota responde 404 nos dois casos)."""
        return await self.notifications.mark_read(id_, actor.id)

    async def mark_all_read(self, actor) -> None:
        await self.notifications.mark_all_read(actor.id)

    async def user(self, user_id: int, title: str, message: str, link: str | None) -> None:
        try:
            await self.notifications.create(Notification(user_id=user_id, title=title, message=message, link=link))
        except Exception as e:  # noqa: BLE001 - avisar é um extra
            log.warning("Aviso para o usuário %s não gravado: %r", user_id, e)

    async def admins(self, title: str, message: str, link: str | None) -> None:
        try:
            for admin in [u for u in await self.users.find_all() if u.is_admin]:
                await self.user(admin.id, title, message, link)
        except Exception as e:  # noqa: BLE001
            log.warning("Aviso para os administradores não gravado: %r", e)


class NoNotifier:
    """Não avisa ninguém (para quem monta os serviços sem o sino)."""

    async def user(self, user_id, title, message, link) -> None:
        return None

    async def admins(self, title, message, link) -> None:
        return None
