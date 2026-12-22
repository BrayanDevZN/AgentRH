"""Operações com o banco: uma classe por tabela, cada uma recebe o `async_sessionmaker`."""

from .base import BaseOperations
from .logged import operation
from .permissions import join_permissions
from .photo import PhotoOperations
from .company import CompanyOperations
from .company_invitation import CompanyInvitationOperations
from .company_member import CompanyMemberOperations
from .chat import ChatOperations
from .chat_file import ChatFileOperations
from .company_photo import CompanyPhotoOperations
from .conversation import ConversationOperations
from .location import LocationOperations
from .dead_letter import DeadLetterOperations
from .execution import ExecutionOperations
from .exec_company import ExecCompanyOperations
from .exec_resume import ExecResumeOperations
from .exec_vacancy import ExecVacancyOperations
from .manage import OperationsManager
from .notification import NotificationOperations
from .resume import ResumeOperations
from .saved_resume import SavedResumeOperations
from .search import SearchOperations
from .search_resume import SearchResumeOperations
from .search_vacancy import SearchVacancyOperations
from .user import UserOperations
from .user_photo import UserPhotoOperations
from .vacancy import VacancyOperations
from .vacancy_invitation import VacancyInvitationOperations
from .vacancy_photo import VacancyPhotoOperations

__all__ = [
    "ExecCompanyOperations", "ExecResumeOperations", "ExecVacancyOperations", "ExecutionOperations",
    "BaseOperations", "CompanyInvitationOperations", "CompanyMemberOperations", "CompanyOperations",
    "ChatOperations", "ChatFileOperations", "ConversationOperations", "CompanyPhotoOperations", "LocationOperations", "DeadLetterOperations", "NotificationOperations", "OperationsManager", "PhotoOperations",
    "ResumeOperations", "SavedResumeOperations",
    "SearchOperations", "SearchResumeOperations", "SearchVacancyOperations", "UserOperations", "UserPhotoOperations",
    "VacancyInvitationOperations", "VacancyOperations", "VacancyPhotoOperations", "join_permissions", "operation",
]
