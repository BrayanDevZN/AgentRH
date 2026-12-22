"""Leitura do corpo das mensagens de cada tópico. Mensagem malformada levanta Invalid: não adianta repetir, vai
direto para a DLQ."""

from __future__ import annotations

import base64
import binascii
import json

import exceptions as ex
from logs import log as _log
from repository.database.models import ChatType, SearchType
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


def parse_search(payload: str) -> tuple[int, SearchType, int, list[dict]]:
    """{"userId": 1, "type": "vacancy"|"resume", "sourceId": 2, "items": [{"vacancy_id"|"saved_resume_id", "score"}]}"""
    what = "Mensagem de busca"
    data = _load(payload, what)
    if not isinstance(data, dict) or data.get("userId") is None or data.get("sourceId") is None or not isinstance(data.get("items"), list):
        raise ex.Invalid(f"{what} inválida")
    try:
        type_ = SearchType(data.get("type"))
        key = "vacancy_id" if type_ == SearchType.VACANCY else "saved_resume_id"
        items = [{key: int(item[key]), "score": float(item["score"])} for item in data["items"]]
    except (KeyError, TypeError, ValueError) as e:
        raise ex.Invalid(f"{what} com tipo ou item inválido") from e
    return _int(data["userId"], what), type_, _int(data["sourceId"], what), items


def parse_chat_vector(payload: str) -> tuple[str, int]:
    """{"action": "upsert"|"delete", "chatId": 1} -> (action, id)"""
    return _parse_vector(payload, "chatId", "Mensagem de chat")


def parse_chat(payload: str) -> tuple[int, int, str, str, ChatType, list[int]]:
    """{"conversationId": 1, "userId": 2, "type": "text", "user": "oi", "assistant": "olá", "fileIds": [3]} ->
    (conversation_id, user_id, user, assistant, type, file_ids). Sem `type`, vale texto."""
    what = "Mensagem de chat"
    data = _load(payload, what)
    if (not isinstance(data, dict) or data.get("conversationId") is None or data.get("userId") is None
            or not isinstance(data.get("user"), str) or not isinstance(data.get("assistant"), str)):
        raise ex.Invalid(f"{what} inválida")
    try:
        type_ = ChatType(data.get("type", ChatType.TEXT.value))
    except ValueError as e:
        raise ex.Invalid(f"{what} com tipo inválido") from e
    raw_ids = data.get("fileIds") or []
    if not isinstance(raw_ids, list):
        raise ex.Invalid(f"{what} com arquivos inválidos")
    file_ids = [_int(i, what) for i in raw_ids]
    return (_int(data["conversationId"], what), _int(data["userId"], what), data["user"], data["assistant"], type_,
            file_ids)


def _card_extra(card: dict) -> dict:
    """Os outros cartões da conversa: vaga encontrada ou atalho para uma tela (sempre um caminho do próprio app)."""
    if card.get("kind") == "vacancy":
        return {"kind": "vacancy"}
    path = card.get("path")
    if card.get("kind") == "page" and isinstance(path, str) and path.startswith("/") and not path.startswith("//"):
        return {"kind": "page", "path": path}
    return {}


def parse_chat_resumes(payload: str) -> list[dict]:
    """Os currículos da troca: "resumes": [{"id": 1, "title": "Backend"}]. Sem o campo, nenhum."""
    what = "Mensagem de chat"
    data = _load(payload, what)
    raw = (data.get("resumes") if isinstance(data, dict) else None) or []
    if not isinstance(raw, list) or not all(isinstance(r, dict) and isinstance(r.get("title"), str) for r in raw):
        raise ex.Invalid(f"{what} com currículos inválidos")
    return [{"id": _int(r.get("id"), what), "title": r["title"],
             **_card_extra(r)} for r in raw]
