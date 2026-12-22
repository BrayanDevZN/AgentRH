"""Executa o envio ou a exclusão de candidatura que a pessoa permitiu na tela."""

from __future__ import annotations

import exceptions as ex
from logs import log as _log
from repository.database.models import User

log = _log.getChild("service.application_actions")


async def run_application_action(applications, actor: User, action: dict) -> tuple[str, list[dict]]:
    """Devolve a resposta para a tela. O dono é conferido de novo pelo service."""
    if action.get("action") == "apply":
        await applications.submit(actor, action["vacancy_id"], None, None, saved_resume_id=action["resume_id"])
        return f"Enviei sua candidatura à vaga **{action['title']}**. A análise já começou.", []
    if action.get("action") != "delete":
        log.error("Ação de candidatura desconhecida: %r", action.get("action"))
        raise ex.Invalid("Ação desconhecida.")
    await applications.delete(actor, action["application_id"])
    return f"Excluí sua candidatura à vaga **{action['title']}**.", []
