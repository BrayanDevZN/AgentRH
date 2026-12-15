"""Leitura do corpo das mensagens de cada tópico. Mensagem malformada levanta Invalid: não adianta repetir, vai
direto para a DLQ."""

from __future__ import annotations

import base64
import binascii
import json

import exceptions as ex
from logs import log as _log
from utils.sender import EmailMessage

log = _log.getChild("consumers.messages")

VECTOR_ACTIONS = ("upsert", "delete")


def _load(payload: str, what: str):
    try:
        return json.loads(payload)
    except (ValueError, TypeError) as e:
        log.warning("%s: corpo não é JSON válido", what)
        raise ex.Invalid(f"{what}: corpo não é JSON válido") from e


def _int(value, what: str) -> int:
    try:
        return int(value)
    except (ValueError, TypeError) as e:
        raise ex.Invalid(f"{what}: id inválido") from e


def parse_analysis(payload: str) -> int:
    """{"resumeId": 1} -> 1"""
    data = _load(payload, "Mensagem de análise")
    resume_id = data.get("resumeId") if isinstance(data, dict) else None
    if resume_id is None:
        raise ex.Invalid("Mensagem de análise sem resumeId")
    return _int(resume_id, "Mensagem de análise")


def parse_email(payload: str) -> EmailMessage:
    """{"to","subject","content","type","image"(base64),"imageType"} -> EmailMessage"""
    data = _load(payload, "Mensagem de e-mail")
    if not isinstance(data, dict):
        raise ex.Invalid("Mensagem de e-mail inválida")
    try:
        image = base64.b64decode(data["image"], validate=True) if data.get("image") else None
    except (binascii.Error, ValueError, TypeError) as e:
        raise ex.Invalid("Mensagem de e-mail com imagem inválida") from e
    return EmailMessage(data.get("to"), data.get("subject"), data.get("content"), data.get("type") or "html",
                        image, data.get("imageType") if image else None)


def _parse_vector(payload: str, id_field: str, what: str) -> tuple[str, int]:
    data = _load(payload, what)
    if not isinstance(data, dict) or data.get("action") not in VECTOR_ACTIONS or data.get(id_field) is None:
        raise ex.Invalid(f"{what} inválida")
    return data["action"], _int(data[id_field], what)


def parse_vacancy_vector(payload: str) -> tuple[str, int]:
    """{"action": "upsert"|"delete", "vacancyId": 1} -> (action, id)"""
    return _parse_vector(payload, "vacancyId", "Mensagem de vaga")


def parse_resume_vector(payload: str) -> tuple[str, int]:
    """{"action": "upsert"|"delete", "savedResumeId": 1} -> (action, id)"""
    return _parse_vector(payload, "savedResumeId", "Mensagem de currículo")
