"""Junta todas as classes de cache-aside num objeto só.

Recebe o `CacheManager` (Redis) e o `OperationsManager` (banco) e entrega a cada classe o cache e a operação da sua
tabela. Cada atributo tem o nome da sua classe em snake_case (UserAside -> user_aside).

    aside = AsideManager(cache, operations)
    user = await aside.user_aside.find_identity_by_public_id(public_id)
"""

from __future__ import annotations

import exceptions as ex
from logs import log as _log

from ..cache import CacheManager
from ..database.operations import OperationsManager
from .company import CompanyAside
from .company_invitation import CompanyInvitationAside
from .company_member import CompanyMemberAside
from .company_photo import CompanyPhotoAside
from .dead_letter import DeadLetterAside
from .notification import NotificationAside
from .resume import ResumeAside
from .saved_resume import SavedResumeAside
from .user import UserAside
from .user_photo import UserPhotoAside
from .vacancy import VacancyAside
from .vacancy_invitation import VacancyInvitationAside
from .vacancy_photo import VacancyPhotoAside

log = _log.getChild("aside")


class AsideManager:
    def __init__(self, cache: CacheManager, operations: OperationsManager):
        if cache is None or operations is None:
            log.critical("AsideManager criado sem cache ou sem operações")
            raise ex.ConfigurationError("AsideManager precisa do CacheManager e do OperationsManager")
        self.user_aside = UserAside(cache, operations.user_operations)
        self.user_photo_aside = UserPhotoAside(cache, operations.user_photo_operations)
        self.company_aside = CompanyAside(cache, operations.company_operations)
        self.company_photo_aside = CompanyPhotoAside(cache, operations.company_photo_operations)
        self.company_member_aside = CompanyMemberAside(cache, operations.company_member_operations)
        self.company_invitation_aside = CompanyInvitationAside(cache, operations.company_invitation_operations)
        self.vacancy_aside = VacancyAside(cache, operations.vacancy_operations)
        self.vacancy_photo_aside = VacancyPhotoAside(cache, operations.vacancy_photo_operations)
        self.vacancy_invitation_aside = VacancyInvitationAside(cache, operations.vacancy_invitation_operations)
        self.resume_aside = ResumeAside(cache, operations.resume_operations)
        self.saved_resume_aside = SavedResumeAside(cache, operations.saved_resume_operations)
        self.notification_aside = NotificationAside(cache, operations.notification_operations)
        self.dead_letter_aside = DeadLetterAside(cache, operations.dead_letter_operations)
        log.info("Cache-aside pronto (13 tabelas)")
