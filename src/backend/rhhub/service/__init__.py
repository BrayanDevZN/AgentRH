"""Casos de uso. Cada serviço recebe as classes do `AsideManager` (dados com cache), o `CacheManager` (códigos e
refresh tokens) e o que mais precisar (e-mail, IA, Qdrant). Nunca acessa as operações do banco direto."""

from .analyze import AnalyzeResumeService, DeliverEmailService
from .auth import AuthService, CodeSent, LoginResult, Session
from .brand import VacancyBrand
from .candidate_search import CandidateSearchService
from .company import CompanyAccess, CompanyService
from .composer import HtmlEmailComposer
from .assistant import AssistantService
from .chat_window import ChatWindow
from .indexing import (ChatVectorService, Indexing, ResumeIndexingService, SaveChatService,
                       VacancyVectorService)
from .notification import NoNotifier, NotificationService
from .recommendation import RecommendationService
from .resume import ResumeService
from .resume_stage import ResumeStageService
from .saved_resume import SavedResumeService
from .user import AdminService, ProfilePhotoService, UserService
from .vacancy import VacancyService
from .vacancy_invite import VacancyInviteService

__all__ = [
    "AdminService", "AnalyzeResumeService", "AuthService", "CandidateSearchService", "CodeSent", "CompanyAccess",
    "AssistantService", "ChatVectorService", "ChatWindow", "SaveChatService", "CompanyService", "DeliverEmailService", "HtmlEmailComposer", "Indexing", "LoginResult", "NoNotifier",
    "NotificationService", "ProfilePhotoService", "RecommendationService", "ResumeIndexingService", "ResumeService",
    "ResumeStageService", "SavedResumeService", "Session", "UserService", "VacancyBrand", "VacancyInviteService",
    "VacancyService", "VacancyVectorService",
]
