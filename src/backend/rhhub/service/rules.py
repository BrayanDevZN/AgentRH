"""Regras de validação dos campos. Cada função devolve o valor normalizado ou lança Invalid (400)."""

import re

import exceptions as ex
from repository.database.models import WorkModel
from repository.database.models import Gender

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


CANDIDATE_PREFERENCES_MAX = 1000
CONVERSATION_NAME_MAX = 120
CHAT_MESSAGE_MAX = 4000


def conversation_name(raw: str | None) -> str:
    """O nome de uma conversa do assistente."""
    value = " ".join((raw or "").split())
    if not value:
        raise ex.Invalid("Informe o nome da conversa.")
    if len(value) > CONVERSATION_NAME_MAX:
        raise ex.Invalid(f"O nome da conversa pode ter no máximo {CONVERSATION_NAME_MAX} caracteres.")
    return value


def chat_message(raw: str | None) -> str:
    """O texto que a pessoa mandou ao assistente (pode ser vazio quando há anexo)."""
    value = (raw or "").strip()
    if len(value) > CHAT_MESSAGE_MAX:
        raise ex.Invalid(f"A mensagem pode ter no máximo {CHAT_MESSAGE_MAX} caracteres.")
    return value


def candidate_preferences(raw: str | None) -> str | None:
    """O que a pessoa prefere numa vaga (opcional): vazio vira None."""
    if raw is None or not raw.strip():
        return None
    value = raw.strip()
    if len(value) > CANDIDATE_PREFERENCES_MAX:
        raise ex.Invalid(f"As preferências podem ter no máximo {CANDIDATE_PREFERENCES_MAX} caracteres.")
    return value


def vacancy_description(raw: str | None) -> str:
    if raw is None or not raw.strip():
        raise ex.Invalid("Informe a descrição da vaga.")
    value = raw.strip()
    if len(value) > VACANCY_DESCRIPTION_MAX:
        raise ex.Invalid(f"A descrição pode ter no máximo {VACANCY_DESCRIPTION_MAX} caracteres.")
    return value


COMPANY_NAME_MAX = 120
COMPANY_TEXT_MAX = 2000
WEBSITE_MAX = 255


def company_name(raw: str | None) -> str:
    if raw is None or not raw.strip():
        raise ex.Invalid("Informe o nome da empresa.")
    value = " ".join(raw.split())
    if len(value) < 2:
        raise ex.Invalid("O nome da empresa precisa ter pelo menos 2 caracteres.")
    if len(value) > COMPANY_NAME_MAX:
        raise ex.Invalid(f"O nome da empresa pode ter no máximo {COMPANY_NAME_MAX} caracteres.")
    return value


def company_description(raw: str | None) -> str | None:
    if raw is None or not raw.strip():
        return None
    value = raw.strip()
    if len(value) > COMPANY_TEXT_MAX:
        raise ex.Invalid(f"A descrição da empresa pode ter no máximo {COMPANY_TEXT_MAX} caracteres.")
    return value


def website(raw: str | None) -> str | None:
    """Site opcional: precisa começar com http:// ou https://."""
    if raw is None or not raw.strip():
        return None
    value = raw.strip()
    if len(value) > WEBSITE_MAX or not re.fullmatch(r"https?://[^\s/$.?#][^\s]*", value, re.IGNORECASE):
        raise ex.Invalid("O site precisa começar com http:// ou https://.")
    return value


NICHE_MAX = 80
LOCATION_MAX = 120


def cnpj(raw: str | None) -> str:
    """CNPJ com 14 dígitos e dígitos verificadores corretos; aceita a máscara 00.000.000/0000-00."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) != 14:
        raise ex.Invalid("O CNPJ precisa ter 14 dígitos.")
    if len(set(digits)) == 1 or not _cnpj_check_digits_ok(digits):
        raise ex.Invalid("CNPJ inválido.")
    return digits


def _cnpj_check_digits_ok(digits: str) -> bool:
    def digit(base: str) -> int:
        weights = [6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2][-len(base):]
        total = sum(int(d) * w for d, w in zip(base, weights))
        rest = total % 11
        return 0 if rest < 2 else 11 - rest

    first = digit(digits[:12])
    return first == int(digits[12]) and digit(digits[:13]) == int(digits[13])


def niche(raw: str | None) -> str:
    if raw is None or not raw.strip():
        raise ex.Invalid("Informe o nicho da empresa (ex.: Tecnologia, Saúde, Varejo).")
    value = " ".join(raw.split())
    if len(value) > NICHE_MAX:
        raise ex.Invalid(f"O nicho pode ter no máximo {NICHE_MAX} caracteres.")
    return value


def instagram(raw: str | None) -> str | None:
    """Instagram opcional: aceita @perfil, perfil ou o link do perfil; guarda só o nome do perfil."""
    if raw is None or not raw.strip():
        return None
    value = raw.strip()
    match = re.fullmatch(r"(?:https?://)?(?:www\.)?instagram\.com/([^/?#\s]+)/?(?:[?#].*)?", value, re.IGNORECASE)
    handle = (match.group(1) if match else value).lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9._]{1,30}", handle):
        raise ex.Invalid("Instagram inválido. Use @perfil ou o link do perfil.")
    return handle


def vacancy_niche(raw: str | None) -> str | None:
    """Opcional: vazio vira None (vale o nicho da empresa)."""
    if raw is None or not raw.strip():
        return None
    value = " ".join(raw.split())
    if len(value) > NICHE_MAX:
        raise ex.Invalid(f"O nicho pode ter no máximo {NICHE_MAX} caracteres.")
    return value


def work_model(raw: str | None) -> WorkModel | None:
    """presencial, hibrido ou remoto; vazio vira None (vagas antigas, sem essa informação)."""
    if raw is None or not raw.strip():
        return None
    value = raw.strip().lower().replace("í", "i")
    try:
        return WorkModel(value)
    except ValueError:
        raise ex.Invalid("Escolha o modelo de trabalho: presencial, híbrido ou remoto.") from None


def require_place(model: WorkModel | None, has_place: bool) -> None:
    """Vaga presencial ou híbrida precisa de local (estado e cidade)."""
    if not has_place and model in (WorkModel.ONSITE, WorkModel.HYBRID):
        raise ex.Invalid("Informe o local da vaga: ela não é remota.")


def address_part(raw: str | None, label: str, maximum: int) -> str | None:
    """Parte opcional do endereço (rua, bairro, número, complemento): vazio vira None."""
    if raw is None or not str(raw).strip():
        return None
    value = " ".join(str(raw).split())
    if len(value) > maximum:
        raise ex.Invalid(f"{label} pode ter no máximo {maximum} caracteres.")
    return value


def zip_code(raw: str | None) -> str | None:
    """CEP opcional: 8 dígitos, guardado como 12345-678."""
    if raw is None or not str(raw).strip():
        return None
    digits = "".join(ch for ch in str(raw) if ch.isdigit())
    if len(digits) != 8:
        raise ex.Invalid("O CEP precisa ter 8 dígitos.")
    return f"{digits[:5]}-{digits[5:]}"


def location(raw: str | None) -> str | None:
    if raw is None or not raw.strip():
        return None
    value = " ".join(raw.split())
    if len(value) > LOCATION_MAX:
        raise ex.Invalid(f"A localização pode ter no máximo {LOCATION_MAX} caracteres.")
    return value
