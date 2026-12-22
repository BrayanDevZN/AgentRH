"""Liga tudo: banco, cache, aside, Qdrant, Kafka e os serviços. Usado pela API (`app/main.py`) e pelo consumer."""

from __future__ import annotations

import secrets
from datetime import datetime, timezone

import exceptions as ex
from agent import build_agent
from auth import AccessPolicy, BcryptPasswordHasher, JwtService
from config.settings import Settings
from logs import log as _log
from producer import ProducerManager
from repository.aside import AsideManager
from repository.cache import CacheManager
from repository.database.manage import DatabaseManager
from repository.vector import VectorManager
from service.confirmations import PendingActions
from service.execution import ExecutionGuard
from service.search_history import SaveSearchService, SearchHistory
from service import (AdminService, AnalyzeResumeService, AuthService, CandidateSearchService, CompanyAccess,
                     CompanyService, DeliverEmailService, HtmlEmailComposer, Indexing, NotificationService,
                     ProfilePhotoService, RecommendationService, ResumeIndexingService, ResumeService, SaveChatService,
                     ChatVectorService, ChatWindow, AssistantService,
                     ResumeStageService, SavedResumeService, UserService, VacancyBrand, VacancyInviteService,
                     VacancyService, VacancyVectorService)
from topics import TopicEnsurer
from utils.audio import build_transcriber
from utils.document import PdfDocxTextExtractor
from utils.google import build_google
from utils.locations import Locations
from utils.zipcodes import ZipCodes
from utils.sender import build_sender

log = _log.getChild("app.container")


def resolve_secret(configured: str) -> str:
    """Com JWT_SECRET usa o valor. Sem ele, gera um segredo aleatório (as sessões acabam ao reiniciar)."""
    if configured and configured.strip():
        return configured
    log.warning("JWT_SECRET não definido: usando um segredo aleatório desta execução (sessões acabam ao reiniciar)")
    return secrets.token_urlsafe(48)


class Container:
    def __init__(self, settings: Settings):
        self.settings = settings
        # ---- infraestrutura ----
        self.database = DatabaseManager.from_settings(settings)
        self.cache = CacheManager.from_settings(settings)
        self.aside = AsideManager(self.cache, self.database.operations)
        self.vector = VectorManager.from_settings(settings)
        self.producer = ProducerManager(settings)
        self.topic_ensurer = TopicEnsurer(settings)
        # ---- peças ----
        self.hasher = BcryptPasswordHasher()
        self.jwt = JwtService(resolve_secret(settings.jwt_secret))
        self.policy = AccessPolicy(settings.admin_email)
        self.sender = build_sender(settings)
        self.composer = HtmlEmailComposer()
        self.agent = build_agent(settings)
        self.transcriber = build_transcriber(settings)
        self.google = build_google(settings)
        self.extractor = PdfDocxTextExtractor()
        self._build_services()

    def _build_services(self) -> None:
        a, s = self.aside, self.settings
        clock = lambda: datetime.now(timezone.utc)  # noqa: E731
        vacancy_indexing = Indexing(self.producer.vacancy_vector_publisher, "Vaga")
        resume_indexing = Indexing(self.producer.resume_vector_publisher, "Currículo salvo")

        self.cities, self.zip_codes = Locations(), ZipCodes()
        self.execution = ExecutionGuard(a.execution_aside, a.exec_vacancy_aside, a.exec_resume_aside,
                                        a.exec_company_aside)
        self.notification_service = NotificationService(a.notification_aside, a.user_aside)
        notifier = self.notification_service
        self.access = CompanyAccess(a.company_member_aside)
        self.brand = VacancyBrand(a.company_aside, a.vacancy_photo_aside, a.company_photo_aside)

        self.auth = AuthService(a.user_aside, self.hasher, self.jwt, self.cache, self.composer, self.sender,
                                self.google, s.is_test, clock, self.policy)
        self.user_service = UserService(a.user_aside, self.hasher, self.cache, self.policy)
        self.photo_service = ProfilePhotoService(a.user_photo_aside, a.user_aside)
        self.admin = AdminService(a.user_aside, self.cache, self.policy)
        self.company_service = CompanyService(
            a.company_aside, a.company_member_aside, a.company_invitation_aside, a.company_photo_aside, a.user_aside,
            a.vacancy_aside, notifier, self.access, vacancy_indexing)
        self.vacancy_service = VacancyService(a.vacancy_aside, a.vacancy_photo_aside, self.policy, a.resume_aside,
                                              self.access, a.company_aside, clock, vacancy_indexing, a.location_aside, self.cities,
                                              self.zip_codes)
        self.resume_service = ResumeService(
            a.resume_aside, a.vacancy_aside, self.extractor, self.producer.analysis_publisher, notifier, self.access,
            a.company_member_aside, clock, a.saved_resume_aside)
        self.stage_service = ResumeStageService(
            a.resume_aside, a.vacancy_aside, a.user_aside, self.producer.email_publisher, self.composer, self.policy,
            notifier, self.access, self.brand)
        self.saved_resume_service = SavedResumeService(a.saved_resume_aside, self.extractor, resume_indexing)
        self.vacancy_invite_service = VacancyInviteService(
            a.vacancy_invitation_aside, a.saved_resume_aside, a.vacancy_aside, a.resume_aside, self.resume_service,
            self.access, notifier, a.company_aside, clock)
        history = SearchHistory(self.producer.search_publisher, a.search_aside, a.search_vacancy_aside,
                                a.search_resume_aside)
        self.recommendation_service = RecommendationService(
            self.vector.vacancy_vector_store, self.extractor, a.vacancy_aside, a.resume_aside, self.resume_service,
            clock, a.saved_resume_aside, self.agent, self.cache, history, self.execution)
        self.candidate_search = CandidateSearchService(
            self.vector.resume_vector_store, a.saved_resume_aside, a.user_aside, a.vacancy_aside, a.resume_aside,
            a.vacancy_invitation_aside, self.access, self.extractor, self.agent,
            self.cache, history)
        # ---- usados pelo consumer ----
        self.analyze = AnalyzeResumeService(
            a.resume_aside, a.vacancy_aside, a.user_aside, self.extractor, self.agent,
            self.producer.email_publisher, notifier, self.composer, self.brand, guard=self.execution)
        self.deliver_email = DeliverEmailService(self.sender)
        self.save_search = SaveSearchService(a.search_aside, a.search_vacancy_aside, a.search_resume_aside)
        self.vacancy_vector_service = VacancyVectorService(a.vacancy_aside, self.vector.vacancy_vector_store,
                                                           a.company_aside, a.location_aside)
        self.chat_window = ChatWindow(self.cache, a.chat_aside)
        chat_indexing = Indexing(self.producer.chat_vector_publisher, "Troca do assistente")
        self.save_chat = SaveChatService(a.conversation_aside, a.chat_aside, chat_indexing, a.chat_file_aside)
        self.chat_vector_service = ChatVectorService(a.chat_aside, a.conversation_aside,
                                                     self.vector.chat_vector_store, a.chat_file_aside)
        self.assistant_service = AssistantService(
            a.conversation_aside, a.chat_aside, a.chat_file_aside, self.chat_window, self.vector.chat_vector_store,
            self.agent, self.producer.chat_publisher, self.cache, self.extractor, self.transcriber,
            self.saved_resume_service, PendingActions(self.cache),
            self.vacancy_service, self.vector.vacancy_vector_store, self.resume_service)
        self.resume_indexing_service = ResumeIndexingService(a.saved_resume_aside, self.extractor,
                                                             self.vector.resume_vector_store)

    async def start(self, migrate: bool = False) -> None:
        """Sobe o banco, confere Redis, Qdrant e tópicos e prepara o admin raiz. Só o banco é obrigatório: Redis,
        Qdrant e Kafka fora do ar viram aviso, e o app sobe."""
        log.info("Iniciando a aplicação (ambiente: %s)", self.settings.environment)
        await self.database.start()
        if migrate:  # antes de criar o admin: o destino ainda precisa estar vazio
            await self.database.make_migrate()
        for name, step in (("Redis", self.cache.test), ("Qdrant", self._start_vector),
                           ("tópicos do Kafka", self.topic_ensurer.ensure)):
            try:
                await step()
            except Exception as e:  # noqa: BLE001
                log.warning("%s indisponível na partida: %s", name, getattr(e, "message", e))
        await self._prepare_root_admin()
        log.info("Aplicação pronta")

    async def _start_vector(self) -> None:
        if self.settings.is_test:
            return
        await self.vector.start()

    async def _prepare_root_admin(self) -> None:
        s = self.settings
        if not s.admin_email.strip():
            # Sem ADMIN_EMAIL o admin raiz é o primeiro administrador, criado em /configurar
            first = await self.aside.user_aside.find_first_admin()
            if first is not None:
                self.policy.root_email = first.email.strip().lower()
                log.info("Admin raiz: %s", first.email)
            else:
                log.info("Nenhum administrador ainda: o primeiro acesso cria o admin em /configurar")
            return
        try:
            admin = await self.auth.ensure_root_admin(s.admin_email, s.admin_password)
            log.info("Admin raiz pronto: %s", admin.email)
        except ex.Conflict:  # a API e o consumer sobem juntos: o outro criou o admin primeiro
            log.info("Admin raiz já criado por outro processo")
        except Exception as e:  # noqa: BLE001
            log.error("Não foi possível preparar o admin raiz: %s", getattr(e, "message", e))

    async def close(self) -> None:
        log.info("Encerrando a aplicação")
        await self.producer.close()
        for name, part in (("Qdrant", self.vector), ("IBGE", self.cities), ("ViaCEP", self.zip_codes), ("IA", self.agent), ("transcrição", self.transcriber), ("Google", self.google), ("Redis", self.cache),
                           ("banco", self.database)):
            try:
                await part.close()
            except Exception as e:  # noqa: BLE001
                log.warning("Falha ao fechar %s: %r", name, e)
