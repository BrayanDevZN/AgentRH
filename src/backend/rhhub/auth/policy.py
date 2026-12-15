"""Política de acesso: quem pode o quê. O admin raiz é o admin cujo e-mail é o ADMIN_EMAIL."""

from __future__ import annotations

from typing import Protocol

import exceptions as ex
from logs import log as _log

log = _log.getChild("auth.policy")


class Actor(Protocol):
    """O que a política precisa saber de um usuário (qualquer objeto com esses campos serve)."""

    id: int | None
    email: str
    is_admin: bool


class AccessPolicy:
    def __init__(self, root_email: str | None):
        self.root_email = (root_email or "").strip().lower()

    def is_root(self, user: Actor) -> bool:
        return user.is_admin and bool(self.root_email) and self.root_email == user.email

    def require_admin(self, actor: Actor) -> None:
        if not actor.is_admin:
            log.warning("%s tentou uma ação de administrador", actor.email)
            raise ex.Forbidden("Apenas administradores podem fazer isso.")

    def require_root(self, actor: Actor) -> None:
        if not self.is_root(actor):
            log.warning("%s tentou uma ação do administrador raiz", actor.email)
            raise ex.Forbidden("Apenas o administrador raiz pode fazer isso.")

    def check_promote(self, actor: Actor, target: Actor) -> None:
        self.require_admin(actor)
        if target.is_admin:
            raise ex.Conflict("Esse usuário já é administrador.")

    def check_demote(self, actor: Actor, target: Actor) -> None:
        self.require_root(actor)
        if not target.is_admin or self.is_root(target):
            log.warning("%s tentou rebaixar %s", actor.email, target.email)
            raise ex.Forbidden("Não é possível rebaixar esse usuário.")

    def check_delete(self, actor: Actor, target: Actor) -> None:
        if self.is_root(target):
            log.warning("%s tentou excluir a conta do administrador raiz", actor.email)
            raise ex.Forbidden("A conta do administrador raiz não pode ser excluída.")
        if actor.id is not None and actor.id == target.id:
            return
        self.require_root(actor)
