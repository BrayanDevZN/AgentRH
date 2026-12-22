"""Valores fixos guardados nas tabelas."""

from enum import Enum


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


class InviteStatus(str, Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"


class DeadLetterStatus(str, Enum):
    FAILED = "failed"
    RESOLVED = "resolved"


class SearchType(str, Enum):
    RESUME = "resume"
    VACANCY = "vacancy"


class ExecutionType(str, Enum):
    INSERT = "insert"
    UPDATE = "update"
    DELETE = "delete"


class WorkModel(str, Enum):
    ONSITE = "presencial"
    HYBRID = "hibrido"
    REMOTE = "remoto"


class ChatType(str, Enum):
    """O que a pessoa mandou na mensagem: texto, imagem, arquivo ou áudio (que vira texto transcrito)."""

    TEXT = "text"
    IMAGE = "image"
    FILE = "file"
    AUDIO = "audio"
