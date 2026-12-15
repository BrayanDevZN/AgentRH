"""Permissões de um membro de empresa. O dono tem todas e nunca as perde. No banco ficam como texto 'a,b,c'."""

from __future__ import annotations

from enum import Enum

import exceptions as ex
from logs import log as _log

log = _log.getChild("service.permissions")


class CompanyPermission(str, Enum):
    VACANCIES = "vacancies"  # criar, editar e excluir as vagas da empresa
    RESUMES = "resumes"  # ver as candidaturas das vagas, baixar os currículos e mover os candidatos de etapa
    MEMBERS = "members"  # convidar pessoas, mudar permissões e remover membros
    COMPANY = "company"  # editar os dados da empresa


ALL_PERMISSIONS = frozenset(CompanyPermission)


def parse_all(raw) -> frozenset[CompanyPermission]:
    """Lista vinda da requisição (textos) em permissões. Levanta Invalid se não for lista ou se houver nome inválido."""
    if raw is None:
        return frozenset()
    if isinstance(raw, str) or not hasattr(raw, "__iter__"):
        raise ex.Invalid("As permissões precisam ser uma lista.")
    found = set()
    for item in raw:
        try:
            found.add(CompanyPermission(str(item).strip().lower()))
        except ValueError:
            log.warning("Permissão inválida recebida: %r", item)
            raise ex.Invalid(f"Permissão inválida: {item}") from None
    return frozenset(found)


def join(permissions) -> str:
    return ",".join(sorted(p.value for p in permissions))


def split(raw: str | None) -> frozenset[CompanyPermission]:
    """Texto do banco em permissões (valores desconhecidos são ignorados, com aviso)."""
    found = set()
    for item in (raw or "").split(","):
        if not item.strip():
            continue
        try:
            found.add(CompanyPermission(item.strip()))
        except ValueError:
            log.warning("Permissão desconhecida no banco ignorada: %r", item)
    return frozenset(found)


def member_can(member, permission: CompanyPermission) -> bool:
    """O dono pode tudo; os outros, o que está nas permissões deles."""
    return bool(member.owner) or permission in split(member.permissions)
