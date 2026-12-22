"""Executa a alteração de currículo que a pessoa permitiu na tela."""

from __future__ import annotations

import exceptions as ex
from logs import log as _log
from repository.database.models import User

log = _log.getChild("service.resume_actions")


async def run_resume_action(saved_resumes, actor: User, action: dict) -> tuple[str, list[dict]]:
    """Devolve a resposta para a tela e os currículos alterados (para o cartão). O dono é conferido pelo service."""
    kind, id_ = action.get("action"), action.get("resume_id")
    if kind == "delete":
        await saved_resumes.delete(actor, id_)
        return f"Excluí o currículo **{action['title']}**.", []
    if kind == "rename":
        resume = await saved_resumes.rename(actor, id_, action["new_title"])
        text = f"Pronto, o currículo agora se chama **{resume.title}**."
    elif kind == "update":
        resume = await saved_resumes.update_from_pages(actor, id_, action["pages"], action.get("color"))
        text = f"Atualizei o currículo **{resume.title}**. Clique no cartão para abrir."
    else:
        log.error("Ação desconhecida: %r", kind)
        raise ex.Invalid("Ação desconhecida.")
    return text, [{"id": resume.id, "title": resume.title}]
