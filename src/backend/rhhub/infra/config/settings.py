"""Configurações lidas das variáveis de ambiente (ver .env.example)."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass


def _env(*names: str, default: str = "") -> str:
    """Primeira variável definida entre os nomes (maiúsculas ou minúsculas)."""
    for name in names:
        for candidate in (name, name.upper(), name.lower()):
            value = os.environ.get(candidate)
            if value is not None and value.strip() != "":
                return value.strip()
    return default


def _bool(value: str, default: bool) -> bool:
    if value == "":
        return default
    return value.lower() in ("1", "true", "yes", "sim", "on")


def _none(value: str | None) -> bool:
    return value is None or value.strip() == "" or value.strip().lower() in ("none", "null")


@dataclass(frozen=True)
class Redis:
    host: str = "localhost"
    port: int = 6379
    password: str = ""

    @property
    def has_password(self) -> bool:
        return not _none(self.password)


@dataclass(frozen=True)
class Kafka:
    url: str = "none"
    api_user: str = "rhhub"
    api_key: str = ""
    consumers_enabled: bool = True
    partitions: int = 3
    retry_interval: float = 2.0
    email_topic: str = "email.send"
    analysis_topic: str = "resume.analysis"

    @property
    def has_api_key(self) -> bool:
        return not _none(self.api_key)


@dataclass(frozen=True)
class Ai:
    openai_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    groq_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    timeout: float = 60.0


@dataclass(frozen=True)
class Email:
    user: str = ""
    password: str = ""


@dataclass(frozen=True)
class Google:
    enabled: bool = False
    client_id: str = ""
    client_secret: str = ""
    redirect_uri: str = ""


@dataclass(frozen=True)
class Settings:
    environment: str = "production"
    database_url: str = "none"
    sqlite_path: str = "./data/rhhub.db"
    pool_size: int = 10
    redis: Redis = Redis()
    kafka: Kafka = Kafka()
    ai: Ai = Ai()
    email: Email = Email()
    google: Google = Google()
    jwt_secret: str = ""
    admin_email: str = ""
    admin_password: str = ""
    rate_limit: int = 60
    global_rate_limit: int = 1000
    frontend_origin: str = ""
    cookie_secure: bool | None = None
    cookie_same_site: str = "Strict"
    cache_enabled: bool = True

    @property
    def is_test(self) -> bool:
        return self.environment.lower() == "test"

    @property
    def origins(self) -> list[str]:
        if not self.frontend_origin.strip():
            return []
        found = []
        for part in self.frontend_origin.split(","):
            origin = _normalize_origin(re.sub(r"^[\"']+|[\"']+$", "", part.strip()))
            if origin:
                found.append(origin)
        return found

    @property
    def home_url(self) -> str:
        origins = self.origins
        return origins[0] + "/" if origins else "/"

    @property
    def secure_cookies(self) -> bool:
        return self.cookie_secure if self.cookie_secure is not None else not self.is_test

    @staticmethod
    def from_env() -> "Settings":
        port = int(_env("REDIS_PORT", default="6379"))
        if not 1 <= port <= 65535:
            raise ValueError(f"REDIS_PORT inválida: {port}")
        secure = _env("COOKIE_SECURE")
        return Settings(
            environment=_env("ENVIRONMENT", default="production"),
            database_url=_env("DATABASE_URL", default="none"),
            sqlite_path=_env("SQLITE_PATH", default="./data/rhhub.db"),
            pool_size=int(_env("DATABASE_POOL_SIZE", default="10")),
            redis=Redis(_env("REDIS_HOST", default="localhost"), port, _env("REDIS_PASSWORD")),
            kafka=Kafka(
                url=_env("KAFKA_URL", "KAFKA_BOOTSTRAP_SERVERS", default="none"),
                api_user=_env("KAFKA_API_USER", default="rhhub"),
                api_key=_env("KAFKA_API_KEY"),
                consumers_enabled=_bool(_env("KAFKA_CONSUMERS_ENABLED"), True),
                retry_interval=float(_env("KAFKA_RETRY_INTERVAL", default="2")),
            ),
            ai=Ai(
                openai_key=_env("OPENAI_API_KEY", "open_ai_key"),
                openai_model=_env("OPENAI_MODEL", default="gpt-4o-mini"),
                openai_base_url=_env("OPENAI_BASE_URL", default="https://api.openai.com/v1"),
                groq_key=_env("GROQ_API_KEY", "groq_key"),
                groq_model=_env("GROQ_MODEL", default="openai/gpt-oss-120b"),
                groq_base_url=_env("GROQ_BASE_URL", default="https://api.groq.com/openai/v1"),
            ),
            email=Email(user=_env("email_user", "EMAIL_USER"), password=_env("password_user", "PASSWORD_USER")),
            google=Google(
                enabled=_bool(_env("GOOGLE_OAUTH_ENABLED"), False),
                client_id=_env("GOOGLE_CLIENT_ID"),
                client_secret=_env("GOOGLE_CLIENT_SECRET"),
                redirect_uri=_env("GOOGLE_REDIRECT_URI"),
            ),
            jwt_secret=_env("JWT_SECRET"),
            admin_email=_env("ADMIN_EMAIL"),
            admin_password=_env("ADMIN_PASSWORD"),
            rate_limit=int(_env("RATE_LIMIT", default="60")),
            global_rate_limit=int(_env("GLOBAL_RATE_LIMIT", default="1000")),
            frontend_origin=_env("FRONTEND_URL", "FRONTEND_ORIGIN"),
            cookie_secure=None if secure == "" else _bool(secure, True),
            cookie_same_site=_env("COOKIE_SAMESITE", default="Strict"),
            cache_enabled=_bool(_env("CACHE_ENABLED"), True),
        )


def _normalize_origin(origin: str) -> str:
    """Garante o esquema e tira a barra do fim. Sem esquema, vira https:// (http:// só para localhost e IPs locais)."""
    value = origin.strip()
    if not value:
        return value
    if "://" not in value:
        host = re.split(r"[/:]", value)[0]
        local = host == "localhost" or host.startswith(("127.", "192.168.", "10."))
        value = ("http://" if local else "https://") + value
    return value.rstrip("/")
