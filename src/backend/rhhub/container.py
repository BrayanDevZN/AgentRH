"""Monta tudo: infraestrutura, repositórios (com ou sem cache) e serviços. Os testes trocam peças pelos `overrides`."""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timezone
from dataclasses import dataclass
from typing import Any

from rhhub.domain.auth import AccessPolicy, JwtService
from rhhub.infra.cache.cached import (CachedNotificationRepository, CachedResumeRepository, CachedUserRepository,
                                      CachedVacancyRepository)
from rhhub.infra.cache.query_cache import QueryCache
from rhhub.infra.config.settings import Settings
from rhhub.infra.database.executor import SqlExecutor
from rhhub.infra.database.repositories import (CompanyRepository, DeadLetterRepository, InvitationRepository,
                                               MemberRepository, NotificationRepository, PhotoRepository,
                                               ResumeRepository, SavedResumeRepository, UserRepository, VacancyInviteRepository,
                                               VacancyRepository)
from rhhub.infra.database.tables import create_tables
from rhhub.infra.database.url import DatabaseUrl
from rhhub.infra.document.extractor import PdfDocxTextExtractor
from rhhub.infra.email.composer import RESOURCES, HtmlEmailComposer
from rhhub.infra.email.sender import build_sender
from rhhub.infra.google.client import build_google
from rhhub.domain import exceptions as ex
from rhhub.infra.llm.providers import build_provider
from rhhub.infra.messaging.kafka import (EmailPublisher, KafkaPublisher, KafkaTopics, PendingResumeRepublisher,
                                         ResumeAnalysisPublisher, ResumeVectorPublisher, TopicEnsurer,
                                         VacancyVectorPublisher)
from rhhub.infra.redis import store as redis_store
from rhhub.infra.redis.adapters import RateLimiter, RefreshTokenStore, VerificationCodeStore
from rhhub.infra.security.hasher import BcryptPasswordHasher
from rhhub.infra.vector.store import Embedder, Reranker, ResumeVectorStore, VacancyVectorStore
from rhhub.service.analyze import AnalyzeResumeService, DeliverEmailService
from rhhub.service.auth import AuthService
from rhhub.service.brand import VacancyBrand
from rhhub.service.candidate_search import CandidateSearchService
from rhhub.service.company import CompanyAccess, CompanyService
from rhhub.service.notification import NotificationService
from rhhub.service.recommendation import RecommendationService
from rhhub.service.resume import ResumeService
from rhhub.service.resume_index import ResumeIndexingService
from rhhub.service.saved_resume import SavedResumeService
from rhhub.service.resume_stage import ResumeStageService
from rhhub.service.user import AdminService, ProfilePhotoService, UserService
from rhhub.service.vector import VacancyIndexing, VacancyVectorService
from rhhub.service.vacancy import VacancyService
from rhhub.service.vacancy_invite import VacancyInviteService

log = logging.getLogger(__name__)


def resolve_secret(configured: str) -> str:
    """Com JWT_SECRET usa o valor. Sem ele, gera um segredo aleatório (as sessões acabam ao reiniciar)."""
    if configured and configured.strip():
        return configured
    log.warning("JWT_SECRET não definido: usando um segredo aleatório desta execução (sessões acabam ao reiniciar)")
    return secrets.token_urlsafe(48)


@dataclass
class Container:
    settings: Settings
    sql: SqlExecutor
    redis: Any
    cache: QueryCache
    users: Any
    vacancies: Any
    resumes: Any
    notifications: Any
    dead_letters: Any
    user_photos: Any
    vacancy_photos: Any
    jwt: JwtService
    policy: AccessPolicy
    hasher: BcryptPasswordHasher
    email_sender: Any
    composer: Any
    ai: Any
    google: Any
    kafka: KafkaPublisher
    topics: KafkaTopics
    analysis_publisher: Any
    email_publisher: Any
    vector_publisher: Any
    embedder: Any
    vector_store: Any
    indexing: VacancyIndexing
    resume_vector_publisher: Any
    resume_vector_store: Any
    resume_indexing: VacancyIndexing
    resume_index_service: ResumeIndexingService
    candidate_search: CandidateSearchService
    vacancy_invite_service: VacancyInviteService
    vector_service: VacancyVectorService
    recommendation_service: RecommendationService
    rate_limiter: Any
    auth: AuthService
    user_service: UserService
    photo_service: ProfilePhotoService
    admin: AdminService
    access: CompanyAccess
    company_service: CompanyService
    vacancy_service: VacancyService
    resume_service: ResumeService
    saved_resume_service: SavedResumeService
    stage_service: ResumeStageService
    notification_service: NotificationService
    analyze: AnalyzeResumeService
    deliver_email: DeliverEmailService
    republisher: PendingResumeRepublisher
    topic_ensurer: TopicEnsurer

    async def start(self) -> None:
        """Cria as tabelas e o admin raiz. Dado inválido do admin só gera log: o app sobe."""
        await create_tables(self.sql)
        s = self.settings
        await self._load_embedder()
        if not s.admin_email.strip():
            # Sem ADMIN_EMAIL o admin raiz é o primeiro administrador, criado pela tela de configuração (/configurar)
            first = await self.users.find_first_admin()
            if first is not None:
                self.policy.root_email = first.email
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

    async def _load_embedder(self) -> None:
        """Carrega o modelo de embeddings assim que o app sobe. Se falhar (sem rede para baixar, por exemplo), só
        avisa: a próxima vez que ele for preciso tenta de novo."""
        if self.settings.is_test or not hasattr(self.vector_store, "warm_up"):
            return
        try:
            await self.vector_store.warm_up()
        except Exception as e:  # noqa: BLE001
            log.error("Não foi possível carregar os modelos de embeddings/reranking: %r", e)

    async def close(self) -> None:
        await self.kafka.close()
        closer = getattr(self.vector_store, "close", None)
        if closer:
            await closer()
        for part in (self.ai, self.google):
            closer = getattr(part, "close", None)
            if closer:
                await closer()
        if self.redis is not None:
            await self.redis.close()
        await self.sql.dispose()


def build(settings: Settings, **overrides) -> Container:
    """`overrides` troca peças (redis, email_sender, ai, kafka, analysis_publisher, email_publisher...)."""
    url = DatabaseUrl.parse(settings.database_url, settings.sqlite_path)
    log.info("Banco: %s", url.describe())
    sql = SqlExecutor(url, settings.pool_size)

    redis = overrides.get("redis") or redis_store.RedisStore(redis_store.connect(settings.redis))
    cache = QueryCache(redis if settings.cache_enabled else None)

    users = UserRepository(sql)
    vacancies = VacancyRepository(sql)
    resumes = ResumeRepository(sql)
    notifications = NotificationRepository(sql)
    if settings.cache_enabled:
        users = CachedUserRepository(users, cache)
        vacancies = CachedVacancyRepository(vacancies, cache)
        resumes = CachedResumeRepository(resumes, cache)
        notifications = CachedNotificationRepository(notifications, cache)

    hasher = BcryptPasswordHasher()
    jwt = JwtService(resolve_secret(settings.jwt_secret))
    policy = AccessPolicy(settings.admin_email)
    sender = overrides.get("email_sender") or build_sender(settings)
    composer = HtmlEmailComposer()
    ai = overrides.get("ai") or build_provider(settings)
    google = overrides.get("google") or build_google(settings)
    extractor = PdfDocxTextExtractor()
    topics = KafkaTopics(settings.kafka.email_topic, settings.kafka.analysis_topic, settings.kafka.partitions,
                         settings.kafka.vector_topic, settings.kafka.resume_vector_topic)
    kafka = overrides.get("kafka") or KafkaPublisher(settings.kafka)
    analysis_pub = overrides.get("analysis_publisher") or ResumeAnalysisPublisher(kafka, topics)
    email_pub = overrides.get("email_publisher") or EmailPublisher(kafka, topics)
    vector_pub = overrides.get("vector_publisher") or VacancyVectorPublisher(kafka, topics)
    embedder = overrides.get("embedder") or Embedder(settings.qdrant)
    reranker = Reranker(settings.qdrant.reranker_name) if settings.qdrant.reranker_name else None
    vector_store = overrides.get("vector_store") or VacancyVectorStore(settings.qdrant, embedder, reranker)
    indexing = VacancyIndexing(vector_pub)
    resume_vector_pub = overrides.get("resume_vector_publisher") or ResumeVectorPublisher(kafka, topics)
    resume_store = overrides.get("resume_vector_store") or ResumeVectorStore(vector_store)
    resume_indexing = VacancyIndexing(resume_vector_pub)  # o mesmo aviso em segundo plano, para o outro tópico
    notification_service = NotificationService(notifications, users)
    prompt = (RESOURCES / "prompt" / "resume_analysis.md").read_text(encoding="utf-8")
    refresh = RefreshTokenStore(redis)
    companies, members, invitations = CompanyRepository(sql), MemberRepository(sql), InvitationRepository(sql)
    access = CompanyAccess(members)
    brand = VacancyBrand(PhotoRepository(sql, "vacancy_photos", "vacancy_id", "Vaga não encontrada"),
                         PhotoRepository(sql, "company_photos", "company_id", "Empresa não encontrada"))
    saved_resumes = SavedResumeRepository(sql)
    vacancy_invites = VacancyInviteRepository(sql)
    resume_service = ResumeService(resumes, vacancies, extractor, analysis_pub, notification_service, access, members,
                                   saved=saved_resumes)

    return Container(
        settings=settings, sql=sql, redis=redis, cache=cache, users=users, vacancies=vacancies, resumes=resumes,
        notifications=notifications, dead_letters=DeadLetterRepository(sql),
        user_photos=PhotoRepository(sql, "user_photos", "user_id", "Usuário não encontrado"),
        vacancy_photos=PhotoRepository(sql, "vacancy_photos", "vacancy_id", "Vaga não encontrada"),
        jwt=jwt, policy=policy, hasher=hasher, email_sender=sender, composer=composer, ai=ai, google=google,
        kafka=kafka, topics=topics, analysis_publisher=analysis_pub, email_publisher=email_pub,
        vector_publisher=vector_pub, embedder=embedder, vector_store=vector_store, indexing=indexing,
        resume_vector_publisher=resume_vector_pub, resume_vector_store=resume_store, resume_indexing=resume_indexing,
        resume_index_service=ResumeIndexingService(saved_resumes, extractor, resume_store),
        candidate_search=CandidateSearchService(resume_store, saved_resumes, users, vacancies, resumes, vacancy_invites,
                                                access, extractor),
        vacancy_invite_service=VacancyInviteService(vacancy_invites, saved_resumes, vacancies, resumes, resume_service,
                                                    access, notification_service),
        vector_service=VacancyVectorService(vacancies, vector_store),
        rate_limiter=RateLimiter(redis),
        auth=AuthService(users, hasher, jwt, refresh, VerificationCodeStore(redis), composer, sender, google,
                         settings.is_test, policy=policy),
        user_service=UserService(users, hasher, refresh, policy),
        photo_service=ProfilePhotoService(PhotoRepository(sql, "user_photos", "user_id", "Usuário não encontrado"),
                                          users),
        admin=AdminService(users, refresh, policy),
        access=access,
        company_service=CompanyService(
            companies, members, invitations, PhotoRepository(sql, "company_photos", "company_id", "Empresa não encontrada"),
            users, vacancies, notification_service, access, indexing),
        vacancy_service=VacancyService(
            vacancies, PhotoRepository(sql, "vacancy_photos", "vacancy_id", "Vaga não encontrada"), policy, resumes,
            access, companies, indexing=indexing),
        resume_service=resume_service,
        saved_resume_service=SavedResumeService(saved_resumes, extractor, resume_indexing),
        recommendation_service=RecommendationService(vector_store, extractor, vacancies, resumes, resume_service,
                                                     lambda: datetime.now(timezone.utc), saved_resumes),
        stage_service=ResumeStageService(resumes, vacancies, users, email_pub, composer, policy,
                                         notification_service, access, brand),
        notification_service=notification_service,
        analyze=AnalyzeResumeService(resumes, vacancies, users, extractor, ai, email_pub, prompt,
                                     notification_service, composer, brand),
        deliver_email=DeliverEmailService(sender),
        republisher=PendingResumeRepublisher(resumes, analysis_pub),
        topic_ensurer=TopicEnsurer(settings.kafka, topics),
    )
