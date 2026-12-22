"""Subagentes do assistente: cada um é uma ferramenta do orquestrador, com prompt e ferramentas próprios."""

from .application import application_agent_tool
from .resume import resume_agent_tool
from .vacancy import vacancy_agent_tool

__all__ = ["application_agent_tool", "resume_agent_tool", "vacancy_agent_tool"]
