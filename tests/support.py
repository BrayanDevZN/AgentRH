"""Peças de teste: Redis em memória, publicadores que só guardam o que recebem, Qdrant falso e um container pronto."""

import uuid

import fakeredis

from app.container import Container
from auth import AccessPolicy
from config.settings import Settings
from repository.aside import AsideManager
from repository.cache import CacheManager
from repository.database.models import AuthProvider, Gender, Role, User


class RecordingPublisher:
    """Faz o papel de um publicador do Kafka: guarda o que seria publicado (e pode falhar sob demanda)."""

    def __init__(self):
        self.sent = []
        self.fail = False

    async def publish(self, *args):
        if self.fail:
            raise RuntimeError("kafka fora do ar")
        self.sent.append(args)


class FakeProducer:
    """Faz o papel do ProducerManager."""

    def __init__(self):
        self.analysis_publisher = RecordingPublisher()
        self.email_publisher = RecordingPublisher()
        self.vacancy_vector_publisher = RecordingPublisher()
        self.resume_vector_publisher = RecordingPublisher()
        self.search_publisher = RecordingPublisher()

    async def close(self):
        return None


class FakeVectorManager:
    """Faz o papel do VectorManager, sem modelos nem Qdrant."""

    def __init__(self):
        self.vacancy_vector_store = FakeVectorStore()
        self.resume_vector_store = FakeResumeStore()

    async def close(self):
        return None


def memory_cache() -> CacheManager:
    cache = CacheManager()  # o cliente real não conecta sozinho: é trocado antes do primeiro uso
    cache.client = fakeredis.FakeAsyncRedis(decode_responses=True)
    return cache


def make_settings(tmp_path, **changes) -> Settings:
    base = dict(environment="test", jwt_secret="t" * 40,
                admin_email="root@gmail.com", admin_password="Senha1234", rate_limit=1000, global_rate_limit=100000)
    base.update(changes)
    return Settings(**base)


def make_container(tmp_path, google=None, **changes) -> Container:
    """O container de verdade (banco SQLite e serviços), com Redis, Kafka e Qdrant falsos."""
    c = Container(make_settings(tmp_path, **changes))
    c.cache = memory_cache()
    c.aside = AsideManager(c.cache, c.database.operations)
    c.vector = FakeVectorManager()
    c.producer = FakeProducer()
    if google is not None:
        c.google = google

    async def no_topics():
        return []

    c.topic_ensurer.ensure = no_topics
    c._build_services()  # os serviços guardam as peças: remonta com as falsas
    return c


def user(id_=1, email="a@gmail.com", role=Role.USER, **kw) -> User:
    return User(id=id_, public_id=kw.get("public_id", uuid.uuid4()), name=kw.get("name", "Ana"), email=email,
                cpf=kw.get("cpf", "12345678901"), age=kw.get("age", 20), gender=kw.get("gender", Gender.FEMALE),
                password=kw.get("password", "hash"), two_factor=False, role=role,
                provider=kw.get("provider", AuthProvider.LOCAL))


def policy(root="root@gmail.com") -> AccessPolicy:
    return AccessPolicy(root)


PDF = b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF"


class FakeVectorStore:
    """Faz o papel do Qdrant sem modelo: as vagas ficam num dicionário e a busca devolve as que tiverem alguma palavra
    do texto (a pontuação é a fração de palavras da vaga que aparecem no texto)."""

    def __init__(self):
        self.points = {}

    async def upsert(self, vacancy_id, name, description, extra=None):
        self.points[vacancy_id] = (name, description)

    async def delete(self, vacancy_id):
        self.points.pop(vacancy_id, None)

    async def ids(self):
        return set(self.points)

    async def outdated(self):
        return set()

    async def query_many(self, texts, limit=10, min_score=None, candidates=None, filters=None):
        words = {w.lower() for t in texts for w in t.split()}
        hits = []
        for vacancy_id, (name, description) in self.points.items():
            own = {w.lower() for w in f"{name} {description}".split()}
            score = len(own & words) / len(own) if own else 0
            if score > 0 and (min_score is None or score >= min_score):
                hits.append({"vacancy_id": vacancy_id, "name": name, "description": description, "score": score})
        return sorted(hits, key=lambda h: h["score"], reverse=True)[:limit]


class FakeResumeStore:
    """Currículos salvos sem modelo: a busca compara palavras do texto da vaga com as do currículo."""

    def __init__(self):
        self.points = {}

    async def upsert(self, saved_resume_id, user_id, content, parts):
        self.points[saved_resume_id] = (user_id, content)

    async def delete(self, saved_resume_id):
        self.points.pop(saved_resume_id, None)

    async def ids(self):
        return set(self.points)

    async def query(self, text, limit=10, min_score=None, candidates=None):
        words = {w.lower() for w in text.split()}
        hits = []
        for rid, (user_id, content) in self.points.items():
            own = {w.lower() for w in content.split()}
            score = len(own & words) / len(own) if own else 0
            if score > 0 and (min_score is None or score >= min_score):
                hits.append({"saved_resume_id": rid, "user_id": user_id, "score": score, "text": content})
        return sorted(hits, key=lambda h: h["score"], reverse=True)[:limit]
