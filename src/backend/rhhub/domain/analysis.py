"""Resposta da IA já interpretada: `DECISÃO | ASSUNTO | HTML`, com a decisão `aproved` ou `recuse`."""

import re
from dataclasses import dataclass

from rhhub.domain import exceptions as ex
from rhhub.domain.models import ResumeStatus

SEPARATOR = " | "
MAX_REASON = 4000
_BLOCKS = re.compile(r"<(head|style|script)\b.*?</\1>", re.I | re.S)
_BREAKS = re.compile(r"<br\s*/?>|</(p|div|tr|li|h[1-6]|table|section)>", re.I)
_CELLS = re.compile(r"</t[dh]>", re.I)
_TAGS = re.compile(r"<[^>]*>", re.S)


def _abbreviate(text: str, limit: int) -> str:
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _without_code_fence(text: str) -> str:
    result = text
    if result.startswith("```"):
        newline = result.find("\n")
        result = "" if newline < 0 else result[newline + 1:]
    if result.endswith("```"):
        result = result[:-3]
    return result.strip()


@dataclass(frozen=True)
class AnalysisResult:
    decision: ResumeStatus
    subject: str
    html: str

    @staticmethod
    def parse(raw: str | None) -> "AnalysisResult":
        """O assunto nunca tem "|"; o segundo separador é o primeiro depois do primeiro (o HTML pode ter)."""
        if raw is None or not raw.strip():
            raise ex.Unprocessable("A IA devolveu uma resposta vazia")
        text = _without_code_fence(raw.strip())
        first = text.find(SEPARATOR)
        second = -1 if first < 0 else text.find(SEPARATOR, first + len(SEPARATOR))
        if first < 0 or second < 0:
            raise ex.Unprocessable("A resposta da IA não segue o formato DECISÃO | ASSUNTO | HTML")
        token = text[:first].strip().lower()
        if token == "aproved":
            decision = ResumeStatus.APROVED
        elif token == "recuse":
            decision = ResumeStatus.RECUSE
        else:
            raise ex.Unprocessable(f"Decisão inválida na resposta da IA: '{_abbreviate(token, 40)}'")
        subject = " ".join(text[first + len(SEPARATOR): second].split())
        html = text[second + len(SEPARATOR):].strip()
        if not subject:
            raise ex.Unprocessable("A resposta da IA veio sem assunto")
        if "<html" not in html.lower():
            raise ex.Unprocessable("A resposta da IA veio sem o corpo HTML")
        return AnalysisResult(decision, subject, html)

    def reason(self) -> str:
        """Texto que fica em resumes.reason: o assunto e o corpo sem as tags, legível no front."""
        body = _BLOCKS.sub(" ", self.html)
        body = _BREAKS.sub("\n", body)
        body = _CELLS.sub(" ", body)
        body = _TAGS.sub("", body)
        for old, new in (("&nbsp;", " "), ("&amp;", "&"), ("&lt;", "<"), ("&gt;", ">"), ("&quot;", '"'),
                         ("&#39;", "'")):
            body = body.replace(old, new)
        body = re.sub(r"[ \t ]+", " ", body)
        body = re.sub(r" ?\n ?", "\n", body)
        body = re.sub(r"\n{3,}", "\n\n", body).strip()
        return _abbreviate(f"{self.subject}\n\n{body}", MAX_REASON)
