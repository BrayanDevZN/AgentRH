"""Leitura dos prompts guardados em agent/prompts/*.md.

    from agent.prompts import load_prompt, join_prompts
    system = join_prompts("resume_analysis")
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import exceptions as ex
from logs import log as _log

log = _log.getChild("agent.prompts")

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
SEPARATOR = "\n\n"


@lru_cache(maxsize=None)
def load_prompt(name: str, directory: Path | None = None) -> str:
    """Lê agent/prompts/{name}.md (o nome vai sem a extensão). Fica em cache depois da primeira leitura."""
    if not name or not name.strip() or "/" in name or "\\" in name or ".." in name:
        log.error("Nome de prompt inválido: %r", name)
        raise ex.Invalid(f"Nome de prompt inválido: {name!r}")
    path = (directory or PROMPTS_DIR) / f"{name.strip()}.md"
    if not path.is_file():
        log.error("Prompt não encontrado: %s", path)
        raise ex.ConfigurationError(f"Prompt não encontrado: {path.name}")
    try:
        text = path.read_text(encoding="utf-8").strip()
    except OSError as e:
        log.error("Não foi possível ler o prompt %s: %r", path, e)
        raise ex.ConfigurationError(f"Não foi possível ler o prompt {path.name}") from e
    if not text:
        log.error("Prompt vazio: %s", path)
        raise ex.ConfigurationError(f"Prompt vazio: {path.name}")
    log.debug("Prompt %s carregado (%d caracteres)", path.name, len(text))
    return text


def list_prompts(directory: Path | None = None) -> list[str]:
    """Nomes (sem extensão) de todos os prompts da pasta."""
    return sorted(p.stem for p in (directory or PROMPTS_DIR).glob("*.md"))


def join_prompts(*names: str, directory: Path | None = None) -> str:
    """Junta vários prompts, na ordem dada, em um só texto de sistema."""
    if not names:
        raise ex.Invalid("Informe ao menos um prompt")
    return SEPARATOR.join(load_prompt(name, directory) for name in names)
