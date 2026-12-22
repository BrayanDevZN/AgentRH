"""Tool `ask_user`: mostra na conversa um cartão de perguntas (marcar opções ou digitar). A resposta da pessoa chega como a
mensagem seguinte, então a tool não espera nada."""

from __future__ import annotations

from typing import Annotated, Literal

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from logs import log as _log

log = _log.getChild("tools.ask")

MAX_QUESTIONS = 5
MAX_OPTIONS = 6
MAX_CARD = 7  # se a IA chamar a tool duas vezes na mesma resposta, as perguntas vão no mesmo cartão
INTRO = "Preciso de algumas informações. Responda no cartão abaixo."


class Question(BaseModel):
    question: str = Field(max_length=150, description="The question, in the user's language.")
    type: Literal["single", "multiple", "text"] = Field(description="single: pick one option. multiple: pick any "
                                                                    "number. text: the user types the answer.")
    options: list[Annotated[str, Field(max_length=80)]] = Field(
        default_factory=list, max_length=MAX_OPTIONS, description="The options of single and multiple (at least 2). "
                                                                  "The card also lets the user type another one.")


class AskInput(BaseModel):
    questions: list[Question] = Field(min_length=1, max_length=MAX_CARD,
                                      description="All the questions at once.")


def ask_user_tool(form: list[dict]) -> StructuredTool:
    """`form`: recebe as perguntas, para a tela montar o cartão."""

    async def run(questions: list) -> str:
        asked = [q.model_dump() if isinstance(q, BaseModel) else dict(q) for q in questions]
        for item in asked:
            if item["type"] == "text":
                item["options"] = []
            elif len(item.get("options") or []) < 2:
                return f"Error: the question {item['question']!r} needs at least 2 options, or use type text."
        known = {item["question"] for item in form}
        form.extend([item for item in asked if item["question"] not in known][:MAX_CARD - len(form)])
        log.info("Cartão com %d pergunta(s)", len(form))
        return INTRO

    return StructuredTool.from_function(
        coroutine=run, name="ask_user", args_schema=AskInput, return_direct=True,
        description="Show the user a card with questions to tick or type, to get information you need before doing "
                    "something. The answers arrive in the user's next message.")
