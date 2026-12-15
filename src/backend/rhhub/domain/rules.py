"""Regras de validação dos campos. Cada função devolve o valor normalizado ou lança Invalid (400)."""

import re

from rhhub.domain import exceptions as ex
from rhhub.domain.models import Gender

EMAIL_SUFFIX = "@gmail.com"
PASSWORD_MIN = 8
PASSWORD_MAX = 72  # limite do BCrypt, em bytes
AGE_MIN = 18
AGE_MAX = 120
NAME_MAX = 120
VACANCY_NAME_MAX = 120
VACANCY_DESCRIPTION_MAX = 5000

_EMAIL_LOCAL = re.compile(r"[a-z0-9](?:[a-z0-9._+-]{0,62}[a-z0-9])?")
_CPF = re.compile(r"\d{11}")
_CODE = re.compile(r"\d{6}")


def email(raw: str | None) -> str:
    """Normaliza para minúsculas e exige terminar exatamente em @gmail.com."""
    if raw is None or not raw.strip():
        raise ex.Invalid("Informe o e-mail.")
    value = raw.strip().lower()
    if not value.endswith(EMAIL_SUFFIX):
        raise ex.Invalid("Use um e-mail @gmail.com.")
    local = value[: -len(EMAIL_SUFFIX)]
    if not _EMAIL_LOCAL.fullmatch(local) or ".." in local:
        raise ex.Invalid("E-mail inválido.")
    return value


def password(raw: str | None) -> str:
    """Mínimo de 8 caracteres, com maiúscula, minúscula e número."""
    if raw is None or len(raw) < PASSWORD_MIN:
        raise ex.Invalid(f"A senha precisa ter no mínimo {PASSWORD_MIN} caracteres.")
    if len(raw.encode("utf-8")) > PASSWORD_MAX:
        raise ex.Invalid(f"A senha pode ter no máximo {PASSWORD_MAX} bytes.")
    if not (any(c.isupper() for c in raw) and any(c.islower() for c in raw) and any(c.isdigit() for c in raw)):
        raise ex.Invalid("A senha precisa ter letra maiúscula, minúscula e número.")
    return raw


def name(raw: str | None) -> str:
    if raw is None or not raw.strip():
        raise ex.Invalid("Informe o nome.")
    value = " ".join(raw.split())
    if len(value) > NAME_MAX:
        raise ex.Invalid(f"O nome pode ter no máximo {NAME_MAX} caracteres.")
    return value


def cpf(raw: str | None) -> str:
    """Exatamente 11 dígitos. Pontos e traço da máscara são aceitos na entrada e removidos."""
    value = re.sub(r"[.\-\s]", "", (raw or "").strip())
    if not _CPF.fullmatch(value):
        raise ex.Invalid("O CPF precisa ter 11 dígitos.")
    return value


def age(raw: int | None) -> int:
    if raw is None or raw < AGE_MIN:
        raise ex.Invalid(f"É preciso ter {AGE_MIN} anos ou mais.")
    if raw > AGE_MAX:
        raise ex.Invalid("Idade inválida.")
    return raw


def gender(raw: str | None) -> Gender:
    try:
        return Gender((raw or "").strip().lower())
    except ValueError:
        raise ex.Invalid("Gênero inválido: use male, female ou other.") from None


def code(raw: str | None) -> str:
    """Código de verificação: 6 dígitos."""
    value = (raw or "").strip()
    if not _CODE.fullmatch(value):
        raise ex.Invalid("O código precisa ter 6 dígitos.")
    return value


def vacancy_name(raw: str | None) -> str:
    if raw is None or not raw.strip():
        raise ex.Invalid("Informe o nome da vaga.")
    value = " ".join(raw.split())
    if len(value) > VACANCY_NAME_MAX:
        raise ex.Invalid(f"O nome da vaga pode ter no máximo {VACANCY_NAME_MAX} caracteres.")
    return value


def optional_text(raw: str | None, label: str) -> str | None:
    """Texto opcional: vazio vira nulo; só se limita o tamanho."""
    if raw is None or not raw.strip():
        return None
    value = raw.strip()
    if len(value) > VACANCY_DESCRIPTION_MAX:
        raise ex.Invalid(f"{label} no máximo {VACANCY_DESCRIPTION_MAX} caracteres.")
    return value


def vacancy_description(raw: str | None) -> str:
    if raw is None or not raw.strip():
        raise ex.Invalid("Informe a descrição da vaga.")
    value = raw.strip()
    if len(value) > VACANCY_DESCRIPTION_MAX:
        raise ex.Invalid(f"A descrição pode ter no máximo {VACANCY_DESCRIPTION_MAX} caracteres.")
    return value
