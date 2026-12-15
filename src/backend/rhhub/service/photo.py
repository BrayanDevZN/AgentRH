"""Validação de imagens (foto de perfil, logo da empresa, capa da vaga): o tipo vem do conteúdo, nunca do cliente."""

from __future__ import annotations

import exceptions as ex
from logs import log as _log

log = _log.getChild("service.photo")

MAX_PHOTO_BYTES = 2 * 1024 * 1024


def validate_photo(content: bytes | None) -> tuple[bytes, str]:
    """(conteúdo, content type). Levanta Invalid se vazia, grande demais ou de um tipo que não é JPEG, PNG ou WebP."""
    if not content:
        raise ex.Invalid("Envie uma imagem.")
    if len(content) > MAX_PHOTO_BYTES:
        log.warning("Imagem recusada por tamanho: %d bytes", len(content))
        raise ex.Invalid("A foto pode ter no máximo 2 MB.")
    return content, _detect(content)


def _detect(b: bytes) -> str:
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    log.warning("Imagem recusada: tipo não reconhecido")
    raise ex.Invalid("A foto precisa ser JPEG, PNG ou WebP.")
