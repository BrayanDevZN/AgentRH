"""Configurações lidas das variáveis de ambiente (ver .env.example) e templates HTML de config/templates."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


TEMPLATES_DIR = Path(__file__).resolve().parent / "templates"


def load_template(name: str, directory: Path | None = None) -> str:
    """Lê o HTML de config/templates/{name}.html (o nome vai sem a extensão)."""
    path = (directory or TEMPLATES_DIR) / f"{name}.html"
    if not path.is_file():
        raise FileNotFoundError(f"Template não encontrado: {path}")
    return path.read_text(encoding="utf-8")


def load_templates(directory: Path | None = None) -> dict[str, str]:
    """Todos os templates da pasta, indexados pelo nome sem extensão."""
    base = directory or TEMPLATES_DIR
    return {p.stem: p.read_text(encoding="utf-8") for p in sorted(base.glob("*.html"))}


def find_env_file(start: Path | None = None) -> Path | None:
    """O .env da raiz do projeto: ENV_FILE se existir; senão o primeiro .env subindo a partir desta pasta e da pasta atual."""
    explicit = os.environ.get("ENV_FILE", "").strip()
    if explicit:
        return Path(explicit) if Path(explicit).is_file() else None
    for base in (start or Path(__file__).resolve(), Path.cwd().resolve()):
        for folder in base.parents if base.is_file() else (base, *base.parents):
            candidate = folder / ".env"
            if candidate.is_file():
                return candidate
    return None


def load_env_file(path: Path | None = None) -> Path | None:
    """Carrega o .env se existir; sem ele, só valem as variáveis do ambiente. Variável já definida no ambiente vence."""
    path = path or find_env_file()
    if path is None:
        return None
    load_dotenv(path, override=False)
    return path


def _env(*names: str, default: str = "") -> str:
    """Primeira variável definida entre os nomes (maiúsculas ou minúsculas)."""
    for name in names:
        for candidate in (name, name.upper(), name.lower()):
            value = os.environ.get(candidate)
            if value is not None and value.strip() != "":
                return value.strip()
    return default


def _url(value: str) -> str | None:
    """Vazia ou "none" é o mesmo que não definida."""
    return None if value.lower() in ("", "none", "null") else value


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
    vector_topic: str = "vacancy.vector"
    resume_vector_topic: str = "resume.vector"
    search_topic: str = "search.save"
    chat_topic: str = "chat.save"  # grava a troca do assistente no banco
    chat_vector_topic: str = "chat.vector"  # indexa a troca no Qdrant

    @property
    def has_api_key(self) -> bool:
        return not _none(self.api_key)


DEFAULT_EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEFAULT_EMBEDDING_DIMENSION = 384  # a dimensão do modelo padrão
DEFAULT_RERANKING_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"  # multilíngue, o mesmo do ancor


@dataclass(frozen=True)
class Qdrant:
    """Busca vetorial das vagas. Sem QDRANT_URL, o banco roda local, em disco (path)."""
    url: str = ""
    key: str = ""
    path: str = "./data/qdrant"
    collection: str = "vacancies"
    resumes_collection: str = "resumes"  # currículos salvos, para a busca de candidatos
    chats_collection: str = "chats"  # memória do assistente: uma troca por ponto
    embedding_model: str = ""   # vazio: o modelo padrão
    reranking_model: str = ""   # vazio: o modelo padrão; "none" desliga o reranking
    dimension: int | None = None  # vazio: 384 no modelo padrão; em outro modelo, a dimensão que ele mesmo informa

    @property
    def has_url(self) -> bool:
        return not _none(self.url)

    @property
    def has_key(self) -> bool:
        return not _none(self.key)

    @property
    def model_name(self) -> str:
        return DEFAULT_EMBEDDING_MODEL if _none(self.embedding_model) else self.embedding_model.strip()

    @property
    def reranker_name(self) -> str | None:
        """Modelo do reranking, ou None quando está desligado (RERANKING_MODEL=none)."""
        raw = self.reranking_model.strip()
        if raw.lower() in ("none", "null", "off", "false", "desligado"):
            return None
        return raw or DEFAULT_RERANKING_MODEL

    @property
    def expected_dimension(self) -> int | None:
        if self.dimension is not None:
            return self.dimension
        return DEFAULT_EMBEDDING_DIMENSION if self.model_name == DEFAULT_EMBEDDING_MODEL else None


@dataclass(frozen=True)
class Ai:
    # Configuração genérica do LangChain: qualquer servidor compatível com a API da OpenAI (OpenAI, Groq, Ollama, vLLM,
    # LM Studio, OpenRouter...). A chave é opcional (servidores locais não pedem).
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    openai_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    groq_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    transcription_base_url: str = ""  # servidor de voz próprio (vazio: OpenAI, Groq ou LLM_BASE_URL, nessa ordem)
    transcription_key: str = ""
    transcription_model: str = ""  # modelo de voz (vazio: whisper-1 na OpenAI e whisper-large-v3-turbo na Groq)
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
    database_url: str | None = None
    pool_size: int = 10
    redis: Redis = Redis()
    kafka: Kafka = Kafka()
    qdrant: Qdrant = Qdrant()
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
        load_env_file()
        port = int(_env("REDIS_PORT", default="6379"))
        if not 1 <= port <= 65535:
            raise ValueError(f"REDIS_PORT inválida: {port}")
        secure = _env("COOKIE_SECURE")
        return Settings(
            environment=_env("ENVIRONMENT", default="production"),
            database_url=_url(_env("DATABASE_URL")),
            pool_size=int(_env("DATABASE_POOL_SIZE", default="10")),
            redis=Redis(_env("REDIS_HOST", default="localhost"), port, _env("REDIS_PASSWORD")),
            kafka=Kafka(
                url=_env("KAFKA_URL", "KAFKA_BOOTSTRAP_SERVERS", default="none"),
                api_user=_env("KAFKA_API_USER", default="rhhub"),
                api_key=_env("KAFKA_API_KEY"),
                consumers_enabled=_bool(_env("KAFKA_CONSUMERS_ENABLED"), True),
                retry_interval=float(_env("KAFKA_RETRY_INTERVAL", default="2")),
                vector_topic=_env("KAFKA_VECTOR_TOPIC", default="vacancy.vector"),
                resume_vector_topic=_env("KAFKA_RESUME_VECTOR_TOPIC", default="resume.vector"),
                search_topic=_env("KAFKA_SEARCH_TOPIC", default="search.save"),
                chat_topic=_env("KAFKA_CHAT_TOPIC", default="chat.save"),
                chat_vector_topic=_env("KAFKA_CHAT_VECTOR_TOPIC", default="chat.vector"),
            ),
            qdrant=Qdrant(
                url=_env("QDRANT_URL"),
                key=_env("QDRANT_KEY", "QDRANT_API_KEY"),
                path=_env("QDRANT_PATH", default="./data/qdrant"),
                collection=_env("QDRANT_COLLECTION", default="vacancies"),
                resumes_collection=_env("QDRANT_RESUMES_COLLECTION", default="resumes"),
                chats_collection=_env("QDRANT_CHATS_COLLECTION", default="chats"),
                embedding_model=_env("EMBEDDING_MODEL"),
                reranking_model=_env("RERANKING_MODEL"),
                dimension=int(_env("EMBEDDING_DIMENSION")) if _env("EMBEDDING_DIMENSION") else None,
            ),
            ai=Ai(
                base_url=_env("LLM_BASE_URL"),
                api_key=_env("LLM_API_KEY"),
                model=_env("LLM_MODEL"),
                openai_key=_env("OPENAI_API_KEY", "open_ai_key"),
                openai_model=_env("OPENAI_MODEL", default="gpt-4o-mini"),
                openai_base_url=_env("OPENAI_BASE_URL", default="https://api.openai.com/v1"),
                groq_key=_env("GROQ_API_KEY", "groq_key"),
                groq_model=_env("GROQ_MODEL", default="openai/gpt-oss-120b"),
                groq_base_url=_env("GROQ_BASE_URL", default="https://api.groq.com/openai/v1"),
                transcription_base_url=_env("TRANSCRIPTION_BASE_URL"),
                transcription_key=_env("TRANSCRIPTION_API_KEY"),
                transcription_model=_env("TRANSCRIPTION_MODEL"),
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
