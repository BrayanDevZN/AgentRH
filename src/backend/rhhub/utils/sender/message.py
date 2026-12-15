"""Mensagem de e-mail e a validação dela."""

from __future__ import annotations

import re
from dataclasses import dataclass

import exceptions as ex
from logs import log as _log

log = _log.getChild("sender")
_EMAIL = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


@dataclass(frozen=True)
class EmailMessage:
    """content é o HTML pronto quando type é html, ou texto puro quando é text."""

    to: str
    subject: str
    content: str
    type: str = "html"
    image: bytes | None = None  # logo embutida no corpo (cid:brand-image), enviada junto com o e-mail
    image_type: str | None = None

    @staticmethod
    def html(to: str, subject: str, html: str, image: bytes | None = None,
             image_type: str | None = None) -> "EmailMessage":
        return EmailMessage(to, subject, html, "html", image, image_type)

    @staticmethod
    def text(to: str, subject: str, text: str) -> "EmailMessage":
        return EmailMessage(to, subject, text, "text")


def validate(message: EmailMessage | None) -> None:
    """type, to (e-mail válido), subject e content são obrigatórios. Levanta Invalid no primeiro problema."""
    problem = _problem(message)
    if problem:
        log.warning("E-mail inválido: %s", problem)
        raise ex.Invalid(problem)


def _problem(m: EmailMessage | None) -> str | None:
    if m is None:
        return "Mensagem de e-mail ausente"
    if m.type not in ("html", "text"):
        return "type é obrigatório"
    if not m.to or not m.to.strip():
        return "to é obrigatório"
    if not _EMAIL.match(m.to.strip()):
        return "to deve ser um e-mail válido"
    if not m.subject or not m.subject.strip():
        return "subject é obrigatório"
    if not m.content or not m.content.strip():
        return "content é obrigatório"
    return None
