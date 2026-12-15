"""Etapas do processo seletivo de uma vaga.

A Triagem (a análise do currículo) é obrigatória e sempre a primeira; por padrão a vaga também tem Entrevista e
Contratado, e o admin pode tirar, trocar ou acrescentar etapas.
"""

import unicodedata

from rhhub.domain import exceptions as ex

SCREENING = "Triagem"
DEFAULT_STAGES: tuple[str, ...] = (SCREENING, "Entrevista", "Contratado")
MAX_STAGES = 10
MAX_NAME = 40


def normalize(raw) -> tuple[str, ...]:
    """Lista nula ou vazia vira o padrão. Espaços e repetições (sem diferenciar maiúsculas) saem; Triagem é a primeira."""
    if raw is None or all(s is None or not str(s).strip() for s in raw):
        return DEFAULT_STAGES
    result = [SCREENING]
    for item in raw:
        if item is None or not str(item).strip():
            continue
        name = " ".join(str(item).split())
        if len(name) > MAX_NAME:
            raise ex.Invalid(f"O nome da etapa pode ter no máximo {MAX_NAME} caracteres.")
        if any(unicodedata.category(c) == "Cc" for c in name):
            raise ex.Invalid("O nome da etapa tem caracteres inválidos.")
        if not any(existing.lower() == name.lower() for existing in result):
            result.append(name)
    if len(result) > MAX_STAGES:
        raise ex.Invalid(f"Uma vaga pode ter no máximo {MAX_STAGES} etapas.")
    return tuple(result)


def join(stages) -> str:
    """Formato do banco: um nome por linha (o nome nunca tem quebra de linha)."""
    return "\n".join(stages)


def parse(stored: str | None) -> tuple[str, ...]:
    if stored is None or not stored.strip():
        return DEFAULT_STAGES
    return tuple(stored.split("\n"))
