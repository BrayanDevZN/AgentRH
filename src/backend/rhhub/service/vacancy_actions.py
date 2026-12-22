"""Executa a alteração de vaga que a pessoa permitiu na tela."""

from __future__ import annotations

import exceptions as ex
from logs import log as _log
from repository.database.models import User

log = _log.getChild("service.vacancy_actions")


async def run_vacancy_action(vacancies, actor: User, action: dict) -> tuple[str, list[dict]]:
    """Devolve a resposta para a tela. A permissão é conferida de novo pelo service."""
    kind, id_ = action.get("action"), action.get("vacancy_id")
    if kind == "delete":
        await vacancies.delete(actor, id_)
        return f"Excluí a vaga **{action['title']}**.", []
    if kind == "update":
        saved = await vacancies.update(actor, id_, **action["fields"])
        return f"Atualizei a vaga **{saved.name}**.", []
    log.error("Ação de vaga desconhecida: %r", kind)
    raise ex.Invalid("Ação desconhecida.")
