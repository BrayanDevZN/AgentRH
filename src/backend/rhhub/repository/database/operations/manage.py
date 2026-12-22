"""Junta todas as operações num objeto só. Recebe o mesmo `async_sessionmaker` que elas e o repassa a cada uma.

    ops = OperationsManager(manager.sessions)
    user = await ops.user_operations.find_by_email("a@b.com")
    await ops.vacancy_operations.save(vacancy)

Cada atributo tem o nome da sua classe em snake_case (UserOperations -> user_operations).
"""

from __future__ import annotations

from logs import log as _log

from .base import SessionMaker
from .chat import ChatOperations
from .chat_file import ChatFileOperations
from .company import CompanyOperations
from .company_invitation import CompanyInvitationOperations
from .company_member import CompanyMemberOperations
from .company_photo import CompanyPhotoOperations
from .conversation import ConversationOperations
from .dead_letter import DeadLetterOperations
from .execution import ExecutionOperations
from .exec_company import ExecCompanyOperations
from .exec_resume import ExecResumeOperations
from .exec_vacancy import ExecVacancyOperations
from .location import LocationOperations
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

log = _log.getChild("operations")


class OperationsManager:
    def __init__(self, sessions: SessionMaker):
        self.user_operations = UserOperations(sessions)
        self.user_photo_operations = UserPhotoOperations(sessions)
        self.company_operations = CompanyOperations(sessions)
        self.company_photo_operations = CompanyPhotoOperations(sessions)
        self.company_member_operations = CompanyMemberOperations(sessions)
        self.company_invitation_operations = CompanyInvitationOperations(sessions)
        self.vacancy_operations = VacancyOperations(sessions)
        self.vacancy_photo_operations = VacancyPhotoOperations(sessions)
        self.location_operations = LocationOperations(sessions)
        self.conversation_operations = ConversationOperations(sessions)
        self.chat_operations = ChatOperations(sessions)
        self.chat_file_operations = ChatFileOperations(sessions)
        self.vacancy_invitation_operations = VacancyInvitationOperations(sessions)
        self.resume_operations = ResumeOperations(sessions)
        self.saved_resume_operations = SavedResumeOperations(sessions)
        self.notification_operations = NotificationOperations(sessions)
        self.dead_letter_operations = DeadLetterOperations(sessions)
        self.search_operations = SearchOperations(sessions)
        self.search_vacancy_operations = SearchVacancyOperations(sessions)
        self.search_resume_operations = SearchResumeOperations(sessions)
        self.execution_operations = ExecutionOperations(sessions)
        self.exec_company_operations = ExecCompanyOperations(sessions)
        self.exec_resume_operations = ExecResumeOperations(sessions)
        self.exec_vacancy_operations = ExecVacancyOperations(sessions)
        log.info("Operações do banco prontas (24 tabelas)")
