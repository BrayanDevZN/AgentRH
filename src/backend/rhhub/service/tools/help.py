"""Ajuda do RhHub: o modelo escolhe os assuntos, a pessoa recebe o texto do manual e um cartão que leva à tela. O
endereço vem sempre da lista fixa: o modelo não escreve link."""

from __future__ import annotations

from enum import Enum

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from logs import log as _log
from repository.database.models import User

from ..help_topics import TOPICS
from ..permissions import CompanyPermission

log = _log.getChild("tools.help")

MAX_TOPICS = 3
Key = Enum("HelpKey", {key: key for key in TOPICS}, type=str)


class HelpInput(BaseModel):
    topics: list[Key] = Field(min_length=1, max_length=MAX_TOPICS, description="The subjects asked about. " + "; ".join(
        f"{key} = {topic.about}" for key, topic in TOPICS.items()))


def app_help_tool(actor: User, access, cards: list[dict]) -> StructuredTool:
    async def allowed(requires: str | None) -> bool:
        if requires is None or actor.is_admin:
            return True
        if requires == "resumes" and access is not None:
            return bool(await access.company_ids_with(actor, CompanyPermission.RESUMES))
        return False

    async def app_help(topics: list) -> str:
        keys = list(dict.fromkeys(getattr(t, "value", t) for t in topics))
        texts = []
        for key in keys:
            topic = TOPICS.get(key)
            if topic is None:
                log.warning("Assunto de ajuda desconhecido: %r", key)
                continue
            texts.append(topic.text)
            page = topic.page
            if await allowed(page.requires) and all((c.get("kind"), c["id"]) != ("page", page.id) for c in cards):
                cards.append({"kind": "page", "id": page.id, "title": page.title, "path": page.path})
        log.info("Ajuda mostrada para %s: %s", actor.email, ", ".join(keys))
        return "\n\n".join(texts) if texts else "Error: unknown subject."

    return StructuredTool.from_function(
        coroutine=app_help, name="app_help", args_schema=HelpInput, return_direct=True,
        description="How RhHub works and how to do things in it, with a card that takes the user to the screen. Its "
                    "text is shown directly to the user.")
