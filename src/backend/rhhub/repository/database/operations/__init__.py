"""Operações com o banco: uma classe por tabela, cada uma recebe o `async_sessionmaker`."""

from .base import BaseOperations
from .logged import operation
from .permissions import join_permissions
from .photo import PhotoOperations
from .company import CompanyOperations
from .company_invitation import CompanyInvitationOperations
from .company_member import CompanyMemberOperations
from .company_photo import CompanyPhotoOperations
from .dead_letter import DeadLetterOperations
from .manage import OperationsManager
from .notification import NotificationOperations
from .resume import ResumeOperations
from .saved_resume import SavedResumeOperations
from .user import UserOperations
from .user_photo import UserPhotoOperations
from .vacancy import VacancyOperations
from .vacancy_invitation import VacancyInvitationOperations
from .vacancy_photo import VacancyPhotoOperations

__all__ = [
    "BaseOperations", "CompanyInvitationOperations", "CompanyMemberOperations", "CompanyOperations",
    "CompanyPhotoOperations", "DeadLetterOperations", "NotificationOperations", "OperationsManager", "PhotoOperations",
    "ResumeOperations", "SavedResumeOperations", "UserOperations", "UserPhotoOperations",
    "VacancyInvitationOperations", "VacancyOperations", "VacancyPhotoOperations", "join_permissions", "operation",
]
