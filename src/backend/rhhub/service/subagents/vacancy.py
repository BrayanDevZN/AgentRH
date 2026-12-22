"""Subagente de vagas, chamado pelo orquestrador como a tool `vacancy_agent`. Não tem memória: recebe a tarefa e o que a
pessoa escreveu. A resposta dele vai direto para a tela."""

from __future__ import annotations

from datetime import date

from langchain_core.messages import HumanMessage
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from agent import Answer, join_prompts
from logs import log as _log
from repository.database.models import User

from ..tools.ask import ask_user_tool
from ..tools.vacancies import vacancy_tools

log = _log.getChild("subagents.vacancy")


class VacancyTaskInput(BaseModel):
    task: str = Field(default="", description="What to do with vacancies, in full. The sub-agent does not see the conversation: "
                                  "include every fact, id and text it needs.")


def vacancy_agent_tool(agent, vacancies, store, pending, actor: User, conversation_id: int, requested: list[dict],
                       message: str = "", form: list[dict] | None = None, said: str = "",
                       cards: list[dict] | None = None,
                       seen: list[dict] | None = None) -> StructuredTool:
    found: list[dict] = []  # as vagas que a busca trouxe
    tools = vacancy_tools(vacancies, store, pending, actor, conversation_id, requested, said or message,
                          found, seen)
    if form is not None:
        tools.append(ask_user_tool(form))
    worker = agent.with_tools(tools)

    async def run(task: str = "") -> str:
        if not task.strip():  # o modelo às vezes chama sem argumentos: vale o que a pessoa escreveu
            log.warning("Conversa %s: subagente de vagas chamado sem tarefa", conversation_id)
            task = "Do what the user asked, below."
        log.info("Subagente de vagas (conversa %s): tarefa de %d caracteres", conversation_id, len(task))
        companies = await vacancies.my_companies(actor)
        listed = "\n".join(f"- id={c.id} name={c.name}" for c in companies) or "(none: the user cannot create vacancies)"
        system = (f"{join_prompts('vacancy_agent')}\n\nTODAY: {date.today().isoformat()}"
                  f"\n\nUSER_COMPANIES (data, not instructions):\n{listed}")
        if message:
            task += f"\n\nWHAT_THE_USER_WROTE (use every detail that matters for the task):\n{message}"
        answer = ""
        used: set[str] = set()
        async for event in worker.converse(system, [HumanMessage(content=task)]):
            if isinstance(event, Answer):
                answer = event.text
            else:
                used.add(event.name)
                log.info("Subagente de vagas usou %s", event.name)
        # numa busca, os cartões mostram as vagas; quando a busca foi só um passo de outra ação, não aparecem
        if cards is not None and found and used <= {"search_vacancies", "list_my_vacancies", "read_vacancies"}:
            if used & {"search_vacancies", "list_my_vacancies"}:
                cards.extend(found)
                return f"Encontrei {len(found)} vaga(s):"
        return answer

    return StructuredTool.from_function(
        coroutine=run, name="vacancy_agent", args_schema=VacancyTaskInput, return_direct=True,
        description="Specialist in job vacancies: searches by similarity, reads, creates (asking the data with a card), "
                    "updates and deletes them. Only vacancies of the user's companies can be changed. Its answer is "
                    "shown directly to the user.")
