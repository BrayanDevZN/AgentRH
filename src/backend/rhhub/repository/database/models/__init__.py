"""Um model por tabela, todos herdando de `Base`. Importar este pacote registra todos em `Base.metadata`."""

from .company import Company
from .company_invitation import CompanyInvitation
from .company_member import CompanyMember
from .company_photo import CompanyPhoto
from .dead_letter import DeadLetter
from .enums import AuthProvider, DeadLetterStatus, Gender, InviteStatus, ResumeStatus, Role
from .notification import Notification
from .resume import Resume
from .saved_resume import SavedResume
from .user import User
from .user_photo import UserPhoto
from .vacancy import Vacancy
from .vacancy_invitation import VacancyInvitation
from .vacancy_photo import VacancyPhoto

__all__ = [
    "AuthProvider", "Company", "CompanyInvitation", "CompanyMember", "CompanyPhoto", "DeadLetter",
    "DeadLetterStatus", "Gender", "InviteStatus", "Notification", "Resume", "ResumeStatus", "Role", "SavedResume",
    "User", "UserPhoto", "Vacancy", "VacancyInvitation", "VacancyPhoto",
]
