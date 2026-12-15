"""Monta tudo: infraestrutura, repositórios (com ou sem cache) e serviços. Os testes trocam peças pelos `overrides`."""

from __future__ import annotations

import logging
import secrets
from dataclasses import dataclass
from typing import Any

from rhhub.domain.auth import AccessPolicy, JwtService
from rhhub.infra.cache.cached import (CachedNotificationRepository, CachedResumeRepository, CachedUserRepository,
                                      CachedVacancyRepository)
from rhhub.infra.cache.query_cache import QueryCache
from rhhub.infra.config.settings import Settings
from rhhub.infra.database.executor import SqlExecutor
from rhhub.infra.database.repositories import (DeadLetterRepository, NotificationRepository, PhotoRepository,
                                               ResumeRepository, UserRepository, VacancyRepository)
from rhhub.infra.database.tables import create_tables
from rhhub.infra.database.url import DatabaseUrl
from rhhub.infra.document.extractor import PdfDocxTextExtractor
from rhhub.infra.email.composer import RESOURCES, HtmlEmailComposer
from rhhub.infra.email.sender import build_sender
from rhhub.infra.google.client import build_google
from rhhub.infra.llm.providers import build_provider
from rhhub.infra.messaging.kafka import (EmailPublisher, KafkaPublisher, KafkaTopics, PendingResumeRepublisher,
                                         ResumeAnalysisPublisher, TopicEnsurer)
from rhhub.infra.redis import store as redis_store
from rhhub.infra.redis.adapters import RateLimiter, RefreshTokenStore, VerificationCodeStore
from rhhub.infra.security.hasher import BcryptPasswordHasher
from rhhub.service.analyze import AnalyzeResumeService, DeliverEmailService
from rhhub.service.auth import AuthService
from rhhub.service.notification import NotificationService
from rhhub.service.resume import ResumeService
from rhhub.service.resume_stage import ResumeStageService
from rhhub.service.user import AdminService, ProfilePhotoService, UserService
from rhhub.service.vacancy import VacancyService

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
    rate_limiter: Any
    auth: AuthService
    user_service: UserService
    photo_service: ProfilePhotoService
    admin: AdminService
    vacancy_service: VacancyService
    resume_service: ResumeService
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
        if not s.admin_email.strip():
            log.info("ADMIN_EMAIL não definido: nenhum admin raiz será criado")
            return
        try:
            admin = await self.auth.ensure_root_admin(s.admin_email, s.admin_password)
            log.info("Admin raiz pronto: %s", admin.email)
        except Exception as e:  # noqa: BLE001
            log.error("Não foi possível preparar o admin raiz: %s", getattr(e, "message", e))

    async def close(self) -> None:
        await self.kafka.close()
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
    topics = KafkaTopics(settings.kafka.email_topic, settings.kafka.analysis_topic, settings.kafka.partitions)
    kafka = overrides.get("kafka") or KafkaPublisher(settings.kafka)
    analysis_pub = overrides.get("analysis_publisher") or ResumeAnalysisPublisher(kafka, topics)
    email_pub = overrides.get("email_publisher") or EmailPublisher(kafka, topics)
    notification_service = NotificationService(notifications, users)
    prompt = (RESOURCES / "prompt" / "resume_analysis.md").read_text(encoding="utf-8")
    refresh = RefreshTokenStore(redis)

    return Container(
        settings=settings, sql=sql, redis=redis, cache=cache, users=users, vacancies=vacancies, resumes=resumes,
        notifications=notifications, dead_letters=DeadLetterRepository(sql),
        user_photos=PhotoRepository(sql, "user_photos", "user_id", "Usuário não encontrado"),
        vacancy_photos=PhotoRepository(sql, "vacancy_photos", "vacancy_id", "Vaga não encontrada"),
        jwt=jwt, policy=policy, hasher=hasher, email_sender=sender, composer=composer, ai=ai, google=google,
        kafka=kafka, topics=topics, analysis_publisher=analysis_pub, email_publisher=email_pub,
        rate_limiter=RateLimiter(redis),
        auth=AuthService(users, hasher, jwt, refresh, VerificationCodeStore(redis), composer, sender, google,
                         settings.is_test),
        user_service=UserService(users, hasher, refresh, policy),
        photo_service=ProfilePhotoService(PhotoRepository(sql, "user_photos", "user_id", "Usuário não encontrado"),
                                          users),
        admin=AdminService(users, refresh, policy),
        vacancy_service=VacancyService(
            vacancies, PhotoRepository(sql, "vacancy_photos", "vacancy_id", "Vaga não encontrada"), policy, resumes),
        resume_service=ResumeService(resumes, vacancies, extractor, analysis_pub, notification_service),
        stage_service=ResumeStageService(resumes, vacancies, users, email_pub, composer, policy,
                                         notification_service),
        notification_service=notification_service,
        analyze=AnalyzeResumeService(resumes, vacancies, users, extractor, ai, email_pub, prompt,
                                     notification_service),
        deliver_email=DeliverEmailService(sender),
        republisher=PendingResumeRepublisher(resumes, analysis_pub),
        topic_ensurer=TopicEnsurer(settings.kafka, topics),
    )
