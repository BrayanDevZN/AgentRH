"""Modelos do domínio. O conteúdo dos arquivos nunca viaja nos modelos (ver ResumeRepository.find_file)."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from enum import Enum

from rhhub.domain import exceptions as ex
from rhhub.domain.stages import DEFAULT_STAGES, SCREENING


class Role(str, Enum):
    USER = "user"
    ADMIN = "admin"


class AuthProvider(str, Enum):
    LOCAL = "local"
    GOOGLE = "google"


class Gender(str, Enum):
    MALE = "male"
    FEMALE = "female"
    OTHER = "other"


class ResumeStatus(str, Enum):
    """Os valores seguem o AgentRH (pending, aproved, recuse) para o front não mudar."""

    PENDING = "pending"
    APROVED = "aproved"
    RECUSE = "recuse"

    @classmethod
    def parse(cls, value: str) -> "ResumeStatus":
        for status in cls:
            if status.value == value.strip().lower():
                return status
        raise ValueError(f"Status desconhecido: {value}")


class DeadLetterStatus(str, Enum):
    FAILED = "failed"
    RESOLVED = "resolved"


class DocumentType(Enum):
    PDF = "application/pdf"
    DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

    @property
    def content_type(self) -> str:
        return self.value


@dataclass(frozen=True)
class User:
    """cpf, age, gender e password_hash são nulos em contas Google."""

    id: int | None
    public_id: uuid.UUID
    name: str
    email: str
    cpf: str | None
    age: int | None
    gender: Gender | None
    password_hash: str | None
    two_factor: bool
    role: Role
    provider: AuthProvider
    google_sub: str | None
    created_at: datetime | None = None

    @property
    def is_admin(self) -> bool:
        return self.role == Role.ADMIN

    @property
    def is_google(self) -> bool:
        return self.provider == AuthProvider.GOOGLE

    def with_password_hash(self, value: str | None) -> "User":
        return replace(self, password_hash=value)

    def with_name(self, value: str) -> "User":
        return replace(self, name=value)

    def with_two_factor(self, enabled: bool) -> "User":
        return replace(self, two_factor=enabled)

    def with_profile(self, cpf: str | None, age: int | None, gender: Gender | None) -> "User":
        return replace(self, cpf=cpf, age=age, gender=gender)

    def with_role(self, role: Role) -> "User":
        return replace(self, role=role)

    def with_google_sub(self, sub: str | None) -> "User":
        return replace(self, google_sub=sub)

    def without_credentials(self) -> "User":
        """A mesma conta sem o hash da senha e sem o id do Google: o que pode ir para o cache."""
        return replace(self, password_hash=None, google_sub=None)


@dataclass(frozen=True)
class Vacancy:
    id: int | None
    name: str
    description: str
    requirements: str | None
    responsibilities: str | None
    created_by: int | None
    created_at: datetime | None
    has_photo: bool = False
    stages: tuple[str, ...] = DEFAULT_STAGES
    expires_at: datetime | None = None
    applicants: int = 0
    company_id: int | None = None
    company_name: str | None = None

    def __post_init__(self):
        object.__setattr__(self, "stages", tuple(self.stages) if self.stages else DEFAULT_STAGES)

    def is_expired(self, now: datetime) -> bool:
        return self.expires_at is not None and self.expires_at <= now


@dataclass(frozen=True)
class Resume:
    id: int | None
    user_id: int
    vacancy_id: int
    file_name: str
    content_type: str
    status: ResumeStatus
    reason: str | None
    created_at: datetime | None = None
    stage: str = SCREENING

    def __post_init__(self):
        if not self.stage or not self.stage.strip():
            object.__setattr__(self, "stage", SCREENING)


@dataclass(frozen=True)
class ResumeFile:
    content: bytes
    file_name: str
    content_type: str


@dataclass(frozen=True)
class SavedResume:
    """Currículo guardado pelo candidato, com o nome que ele escolheu, para se candidatar sem enviar o arquivo de novo."""

    id: int | None
    user_id: int
    title: str
    file_name: str
    content_type: str
    created_at: datetime | None = None


class InviteStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"


@dataclass(frozen=True)
class VacancyInvite:
    """Convite de uma empresa para um candidato se candidatar a uma vaga, usando um currículo que ele salvou."""

    id: int | None
    vacancy_id: int
    user_id: int
    saved_resume_id: int | None
    invited_by: int | None
    status: InviteStatus = InviteStatus.PENDING
    created_at: datetime | None = None
    responded_at: datetime | None = None
    vacancy_name: str | None = None
    company_id: int | None = None
    company_name: str | None = None
    resume_title: str | None = None


@dataclass(frozen=True)
class Notification:
    id: int | None
    user_id: int
    title: str
    message: str
    link: str | None
    read: bool
    created_at: datetime | None = None


@dataclass(frozen=True)
class DeadLetter:
    id: int | None
    topic: str
    key: str | None
    partition: int | None
    offset: int | None
    payload: str
    error_type: str
    error_message: str | None
    attempts: int
    status: DeadLetterStatus = DeadLetterStatus.FAILED
    created_at: datetime | None = None
    resolved_at: datetime | None = None

    @staticmethod
    def failed(topic, key, partition, offset, payload, error: BaseException, attempts: int) -> "DeadLetter":
        kind = type(error)
        return DeadLetter(None, topic, key, partition, offset, payload, f"{kind.__module__}.{kind.__qualname__}",
                          str(error), attempts)


MAX_PHOTO_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class ProfilePhoto:
    """Foto: o tipo vem do conteúdo (assinatura do arquivo), nunca do que o cliente declarou."""

    content: bytes
    content_type: str

    @staticmethod
    def of(content: bytes | None) -> "ProfilePhoto":
        if not content:
            raise ex.Invalid("Envie uma imagem.")
        if len(content) > MAX_PHOTO_BYTES:
            raise ex.Invalid("A foto pode ter no máximo 2 MB.")
        return ProfilePhoto(content, _detect(content))


def _detect(b: bytes) -> str:
    if b[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP":
        return "image/webp"
    raise ex.Invalid("A foto precisa ser JPEG, PNG ou WebP.")


@dataclass(frozen=True)
class EmailMessage:
    """content é o HTML pronto quando type é html, ou texto puro quando é text."""

    to: str
    subject: str
    content: str
    type: str = "html"
    image: bytes | None = None  # logo/foto embutida no corpo (cid:brand-image), enviada junto com o e-mail
    image_type: str | None = None

    @staticmethod
    def html(to: str, subject: str, html: str, image: "ProfilePhoto | None" = None) -> "EmailMessage":
        if image is None:
            return EmailMessage(to, subject, html, "html")
        return EmailMessage(to, subject, html, "html", image.content, image.content_type)

    @staticmethod
    def text(to: str, subject: str, text: str) -> "EmailMessage":
        return EmailMessage(to, subject, text, "text")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class CompanyPermission(str, Enum):
    """O que um membro pode fazer na empresa. O dono (quem criou) tem todas e não perde nenhuma."""

    VACANCIES = "vacancies"  # criar, editar e excluir as vagas da empresa
    RESUMES = "resumes"  # ver as candidaturas das vagas, baixar os currículos e mover os candidatos de etapa
    MEMBERS = "members"  # convidar pessoas, mudar permissões e remover membros
    COMPANY = "company"  # editar os dados da empresa

    @staticmethod
    def parse_all(raw) -> frozenset["CompanyPermission"]:
        if raw is None:
            return frozenset()
        if isinstance(raw, str) or not hasattr(raw, "__iter__"):
            raise ex.Invalid("As permissões precisam ser uma lista.")
        found = set()
        for item in raw:
            try:
                found.add(CompanyPermission(str(item).strip().lower()))
            except ValueError:
                raise ex.Invalid(f"Permissão inválida: {item}") from None
        return frozenset(found)

    @staticmethod
    def join(permissions) -> str:
        return ",".join(sorted(p.value for p in permissions))

    @staticmethod
    def split(raw: str | None) -> frozenset["CompanyPermission"]:
        return frozenset(CompanyPermission(p) for p in (raw or "").split(",") if p.strip())


ALL_PERMISSIONS = frozenset(CompanyPermission)


@dataclass(frozen=True)
class Company:
    id: int | None
    name: str
    cnpj: str
    niche: str
    description: str | None
    website: str | None
    location: str | None
    created_by: int | None
    created_at: datetime | None = None
    members: int = 0
    vacancies: int = 0
    has_photo: bool = False
    instagram: str | None = None


@dataclass(frozen=True)
class Membership:
    id: int | None
    company_id: int
    user_id: int
    owner: bool
    permissions: frozenset
    created_at: datetime | None = None
    user_public_id: uuid.UUID | None = None
    user_name: str | None = None
    user_email: str | None = None

    def can(self, permission: CompanyPermission) -> bool:
        return self.owner or permission in self.permissions


@dataclass(frozen=True)
class Invitation:
    id: int | None
    company_id: int
    email: str
    permissions: frozenset
    invited_by: int | None
    created_at: datetime | None = None
    company_name: str | None = None
