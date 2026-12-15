"""Resposta da IA já interpretada: `DECISÃO | ASSUNTO | HTML`, com a decisão `aproved` ou `recuse`."""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, ValidationError, field_validator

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


_PLACEHOLDER_SUBJECTS = {"professional subject text", "subject_text", "subject text"}
_FORBIDDEN_TAGS = re.compile(r"<\s*(script|iframe|form|object|embed)\b", re.I)
MAX_SUBJECT_CHARS = 200
MAX_SUBJECT_WORDS = 25


_PLACEHOLDER = re.compile(r"\[[A-Za-zÀ-ÿ][^\[\]<>]{1,60}\]|\{\{[^}]*\}\}")


def _unfilled(html: str) -> str | None:
    """Um marcador que a IA deixou sem preencher, como `[Candidate Name]` ou `[Decision]`."""
    found = _PLACEHOLDER.search(_TAGS.sub(" ", _BLOCKS.sub(" ", html)))
    return found.group(0) if found else None


def _has_text(html: str) -> bool:
    """Corpo com mensagem de verdade: sem as tags, sobram pelo menos duas palavras (não só pontinhos)."""
    text = _TAGS.sub(" ", _BLOCKS.sub(" ", html))
    return len(re.findall(r"[^\W\d_]{2,}", text)) >= 2


class AnalysisOutput(BaseModel):
    """O contrato da resposta da IA: `DECISÃO | ASSUNTO | HTML`. Qualquer violação vira um erro que a análise usa para
    pedir uma nova resposta (as mensagens vão em inglês porque são devolvidas à IA)."""

    decision: Literal["aproved", "recuse"]
    subject: str
    html: str

    @field_validator("decision", mode="before")
    @classmethod
    def _decision(cls, value):
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("subject")
    @classmethod
    def _subject(cls, value: str) -> str:
        if not value:
            raise ValueError("the subject is empty; write a real subject line")
        if value.strip("\"'`").lower() in _PLACEHOLDER_SUBJECTS:
            raise ValueError("the subject is the example placeholder; write a real subject for this candidate")
        if "<" in value or ">" in value:
            raise ValueError("the subject must be plain text without HTML")
        if len(value) > MAX_SUBJECT_CHARS or len(value.split()) > MAX_SUBJECT_WORDS:
            raise ValueError(f"the subject is too long; use one short line (up to {MAX_SUBJECT_WORDS} words)")
        return value

    @field_validator("html")
    @classmethod
    def _html(cls, value: str) -> str:
        lowered = value.lower()
        if not lowered.startswith("<!doctype html"):
            raise ValueError("the body must start with <!DOCTYPE html>")
        if not lowered.endswith("</html>"):
            raise ValueError("the body must end with </html>")
        if "<body" not in lowered:
            raise ValueError("the body HTML has no <body> element")
        if _FORBIDDEN_TAGS.search(value):
            raise ValueError("the body HTML must not contain script, iframe, form, object or embed")
        marker = _unfilled(value)
        if marker:
            raise ValueError(f"the body HTML still contains the unfilled placeholder {marker}; replace every "
                             "bracketed or templated marker with the real content for this candidate")
        if not _has_text(value):
            raise ValueError("the body HTML has no written message (it is empty or only a placeholder); write the "
                             "complete email text")
        return value


def _problems(error: ValidationError) -> str:
    return "; ".join(f"{'.'.join(str(p) for p in e['loc'])}: {e['msg'].removeprefix('Value error, ')}"
                     for e in error.errors())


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
        subject = " ".join(text[first + len(SEPARATOR): second].split())
        html = text[second + len(SEPARATOR):].strip()
        try:
            out = AnalysisOutput(decision=text[:first], subject=subject, html=html)
        except ValidationError as e:
            raise ex.Unprocessable(f"A resposta da IA não segue o formato: {_problems(e)}") from None
        decision = ResumeStatus.APROVED if out.decision == "aproved" else ResumeStatus.RECUSE
        return AnalysisResult(decision, out.subject, out.html)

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

